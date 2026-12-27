"""Exercise the real HTTP and A* path using only loopback and synthetic pads."""
import copy
import json
import os
import threading
import tempfile
from pathlib import Path
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from chippilot import ai, design, live, route_ai, routing, route_rules


def small_board():
    cfg=route_rules.load_rules()
    cfg.update(passes=1,nets={"PRIVATE":{"width":9,"maxVias":0}})
    pads=[dict(net=n,ref="SECRET"+str(i),pin=str(x),x=x,y=y,rotation=0,layer=1,shape=["RECT",24,24])
          for i,(n,y) in enumerate((("PRIVATE",70),("MCLK",170),("3V3",270),("GND",370)))
          for x in (60,340)]
    return routing.Router(pads,[400,460],cfg=cfg)


class Endpoint(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        obj=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.sent.append((self.path,self.headers.get("Authorization"),obj))
        self.send_response(self.server.status)
        if self.server.status==302:
            self.send_header("Location",self.server.url+"/redirected")
        self.end_headers()
        self.wfile.write(self.server.body)

    def do_GET(self):
        self.server.sent.append("redirected")
        self.send_response(403)
        self.end_headers()


def reply(focus,finish="stop"):
    message={"content":json.dumps({"focus":focus})}
    return json.dumps({"choices":[{"message":message,"finish_reason":finish}]}).encode()


class Strategy(unittest.TestCase):
    def start(self,server):
        threading.Thread(target=server.serve_forever,args=(.02,),daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return "http://127.0.0.1:"+str(server.server_port)

    def setUp(self):
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Endpoint)
        self.server.sent=[]
        self.server.status=200
        self.server.body=reply([{"id":"N1","mode":"short"}])
        self.server.url=self.start(self.server)
        self.key="test-key-placeholder"
        self.cfg=ai.resolve_config("compatible",model="mock",base_url=self.server.url+"/v1",api_key=self.key)
        self.opts=dict(goal="compact",note="缩短 [PRIVATE]",revision=self.cfg.revision)
        self.req=route_ai.from_ui(self.opts,self.cfg,True)

    def test_standalone_and_preflight_offline(self):
        baseline=small_board().run()
        self.assertEqual(len(baseline["attempts"]),1)
        self.assertNotIn("origin",baseline["attempts"][0])
        self.assertIsNone(route_ai.from_ui(None,self.cfg,True))
        url=self.bridge()
        data=self.post(url+"/api/design/preflight",dict(route=True,aiRouting=self.opts))
        self.assertIn("预检未请求 API",data["checks"][-1]["detail"])
        self.assertFalse(self.server.sent)

    def test_real_transport_search_and_data_minimization(self):
        r=small_board()
        cfg=copy.deepcopy(r.cfg)
        self.server.body=reply([dict(id="N3",mode="straight"),dict(id="N1",mode="top")])
        report={}
        plans=r.candidates(strategy=self.req,record=report)
        self.assertEqual(len(self.server.sent),1)
        path,key,obj=self.server.sent[0]
        self.assertEqual((path,key),("/v1/chat/completions","Bearer "+self.key))
        self.assertFalse(obj["stream"])
        data=json.loads(obj["messages"][1]["content"])
        self.assertEqual(data["note"],"缩短 N3")
        self.assertNotIn("SECRET",str(obj))
        self.assertNotIn("PRIVATE",str(obj))
        self.assertNotIn(self.key,str(obj)+str(report)+repr(self.req))
        self.assertEqual(data["nets"][2]["actual"]["length"],280)
        self.assertEqual(report["focus"][0],dict(net="PRIVATE",mode="straight"))
        self.assertEqual(report["feasible"],1)
        self.assertEqual(plans[0]["attempts"][1]["duplicateOf"],1)
        self.assertEqual(plans[0]["order"],["GND","3V3","MCLK","PRIVATE"])
        self.assertEqual(cfg,r.cfg)
        self.assertEqual(plans[0]["rules"]["PRIVATE"]["width"],9)
        self.assertFalse(r.bias or r.tie_rank)

    def test_guidance_reaches_local_search(self):
        r=small_board()
        original=r.path
        observed=[]
        def observe(n,*args,**kw):
            observed.append((n,r.bias.get(n)))
            return original(n,*args,**kw)
        with patch.object(r,"path",side_effect=observe):
            r.candidates(strategy=self.req,record={})
        self.assertIn(("3V3",route_ai.COST["short"]),observed)
        self.assertIn(("3V3",None),observed)

    def test_rejected_guidance_keeps_baseline(self):
        r=small_board()
        original=r.candidate
        def trial(t):
            if r.bias:
                raise ValueError("模拟不可达")
            return original(t)
        report={}
        with patch.object(r,"candidate",side_effect=trial):
            plans=r.candidates(strategy=self.req,record=report)
        self.assertEqual(plans[0]["selected"],1)
        self.assertEqual(report["feasible"],0)
        self.assertIn("模拟不可达",plans[0]["attempts"][1]["error"])

    def test_fallback_if_no_baseline_feasible(self):
        r=small_board()
        original=r.candidate
        def trial(t):
            if not r.bias:
                raise ValueError("模拟不可达")
            return original(t)
        report={}
        with patch.object(r,"candidate",side_effect=trial):
            plans=r.candidates(strategy=self.req,record=report)
        self.assertEqual(plans[0]["selected"],2)
        self.assertIsNone(report["baseline"])
        self.assertNotIn("actual",self.server.sent[0][2]["messages"][1]["content"])

    def test_replay_integrity_and_no_upstream(self):
        record={}
        r=small_board()
        r.candidates(strategy=self.req,record=record)
        with tempfile.TemporaryDirectory() as folder:
            file=Path(folder)/"report.json"
            file.write_text(json.dumps(dict(aiRouting=record)),encoding="utf8")
            strategy=route_ai.Replay(file)
            seen={}
            small_board().candidates(strategy=strategy,record=seen)
            self.assertEqual(seen["source"],"replay")
            self.assertEqual(seen["focus"],record["focus"])
            r.cfg["threeW"]=4
            with self.assertRaisesRegex(ValueError,"不匹配"):
                r.candidates(strategy=strategy)
            record["focus"][0]["width"]=2
            file.write_text(json.dumps(dict(aiRouting=record)),encoding="utf8")
            with self.assertRaisesRegex(ValueError,"格式错误"):
                small_board().candidates(strategy=strategy)
            self.assertEqual(len(self.server.sent),1)

    def test_replay_ui_is_bounded(self):
        for name in ("R1","DeepLoop"):
            opt=route_ai.from_ui({"replay":name},None,True)
            self.assertTrue(opt.source.is_file())
            self.assertEqual(opt.source.stem,name)
            with self.assertRaises(ValueError):
                route_ai.from_ui({"replay":name},None,False)
        with self.assertRaises(ValueError):
            route_ai.from_ui({"replay":"../config/routing"},None,True)

    def test_isolated_final_attempt(self):
        r=small_board()
        r.cfg["passes"]=3
        self.server.body=reply([dict(id=n,mode="quiet") for n in ("N3","N1","N2")])
        b=r.candidates(strategy=self.req)[0]
        self.assertEqual(b["attempts"][-1]["focus"],["PRIVATE","3V3"])
        self.assertEqual(b["attempts"][-1]["seed"],1)
        self.assertEqual(b["attempts"][3]["focus"],["PRIVATE","3V3","MCLK"])
        self.assertEqual(len(self.server.sent),1)

    def test_config_binding_and_opt_in(self):
        for opts,cfg,route in [(self.opts,None,True),(self.opts,self.cfg,False),
                (dict(self.opts,revision="changed"),self.cfg,True),
                (dict(self.opts,goal="unsafe"),self.cfg,True),
                (dict(self.opts,api_key="other"),self.cfg,True),
                (dict(self.opts,note=self.key),self.cfg,True),
                (dict(self.opts,note="X"*241),self.cfg,True)]:
            with self.assertRaises(ValueError):
                route_ai.from_ui(opts,cfg,route)
        with self.assertRaises(ValueError):
            design.build(route=False,strategy=self.req)
        self.assertFalse(self.server.sent)

    def test_environment_keys_not_forwarded_to_changed_endpoint(self):
        env=dict(CHIPPILOT_AI_API_KEY=self.key,CHIPPILOT_AI_PROVIDER="compatible",
                 CHIPPILOT_AI_BASE_URL="https://configured.example/v1",OPENAI_API_KEY=self.key)
        with patch.dict(os.environ,env,clear=True):
            cfg=ai.resolve_config("compatible","abc",base_url="https://other.example/v1")
            self.assertFalse(cfg.api_key)
            with self.assertRaises(ai.AIConfigError):
                ai.resolve_config("openai",base_url="https://other.example/v1")

    def test_remote_plaintext_disallowed(self):
        for host in ("192.0.2.1","localhost.example","127.0.0.1.example"):
            with self.assertRaises(ValueError):
                route_ai.Request(ai.AIConfig("compatible","test","http://"+host+"/v1"))

    def test_no_redirect_or_error_body_disclosure(self):
        self.server.body=self.key.encode()
        for code in (302,401,429,500):
            self.server.status=code
            with self.assertRaisesRegex(ValueError,str(code)) as raised:
                route_ai.probe(self.cfg)
            self.assertNotIn(self.key,str(raised.exception))
        self.assertEqual(len(self.server.sent),4)

    def test_bad_response_aborts(self):
        for body in (b"<html>",b"x"*(ai.MAX_RESPONSE_BYTES+1),reply([dict(id="N1",mode="top")],"length"),
                     reply([dict(id="N1",mode="short",maxVias=1)])):
            self.server.body=body
            with self.assertRaises(ValueError):
                small_board().candidates(strategy=self.req)

    def test_strict_schema(self):
        aliases={"N1":"A"}
        ok=dict(id="N1",mode="quiet")
        for items in ([],[ok,ok],[dict(ok,width=2)],[dict(ok,id="GND")],[dict(ok,mode="script")],
                      [dict(ok,id=[])],[dict(ok,mode={})],[None], [ok]*13):
            with self.assertRaises(ValueError):
                route_ai.parse(json.dumps(dict(focus=items)),aliases)
        for text in ('{"focus":[],"focus":[{"id":"N1","mode":"top"}]}',
                     '{"focus":[{"id":"N1","mode":"top"}],"code":"do()"}'):
            with self.assertRaises(ValueError):
                route_ai.parse(text,aliases)
        self.assertEqual(route_ai.parse("\x60\x60\x60json\n"+json.dumps(dict(focus=[ok]))+"\n\x60\x60\x60",aliases),{"A":"quiet"})

    def test_unknown_reference_not_sent(self):
        with self.assertRaisesRegex(ValueError,"方括号"):
            small_board().candidates(strategy=route_ai.Request(self.cfg,note="[GND]"))
        self.assertFalse(self.server.sent)

    def bridge(self):
        server,_=live.create_server(0,token="route-test",ai_config=self.cfg)
        return self.start(server)

    def post(self,url,body,token="route-test"):
        req=urllib.request.Request(url,json.dumps(body).encode(),{"X-ChipPilot-Token":token})
        with urllib.request.urlopen(req,timeout=5) as f:
            return json.load(f)

    def test_probe_needs_token_and_current_provider(self):
        url=self.bridge()+"/api/ai/route-probe"
        data=dict(revision=self.cfg.revision)
        with self.assertRaises(urllib.error.HTTPError):
            self.post(url,data,"bad")
        with self.assertRaises(urllib.error.HTTPError):
            self.post(url,dict(revision="stale"))
        self.assertFalse(self.server.sent)
        self.assertTrue(self.post(url,data)["result"]["passed"])
        self.assertEqual(len(self.server.sent),1)

    def test_build_explicit_dispatch(self):
        url=self.bridge()+"/api/design/build"
        with patch.object(design,"build",return_value={}) as build:
            self.post(url,dict(route=True))
            self.assertIsNone(build.call_args.kwargs["strategy"])
            self.post(url,dict(route=True,aiRouting=self.opts))
            self.assertEqual(build.call_args.kwargs["strategy"],self.req)
            for spec in ({"route":False},{"route":False,"existing":True,"source":"a.eprj3"}):
                with self.assertRaises(urllib.error.HTTPError):
                    self.post(url,dict(spec,aiRouting=self.opts))
            self.assertEqual(build.call_count,2)


if __name__=="__main__":
    unittest.main()

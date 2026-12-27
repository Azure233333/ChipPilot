"""Regression checks for centered lanes, geometric cleanup and physical scoring."""
from copy import deepcopy
import unittest
from chippilot import copper, route_rules, routing
from chippilot.finishing import polish, short_spans
from chippilot.junctions import bevels


def pad(n, x, y, i):
    return dict(net=n, ref="U"+str(i),pin=n,x=x,y=y,rotation=0,layer=1,shape=["RECT",20,20])


def bundle(horizontal=False):
    cfg=route_rules.load_rules()
    nets=["A","B","C","D"]
    cfg["groups"]=[dict(mode="fanout",pitch=50,endPitch=110,maxSkew=26,nets=nets)]
    pads=[]
    for i,n in enumerate(nets):
        for j,p in enumerate(((150+i*50,70),(60+i*110,350))):
            pads.append(pad(n,*(p[::-1] if horizontal else p),j))
    return cfg,pads


class Fanout(unittest.TestCase):
    def test_mirrored_in_both_axes(self):
        for horizontal in (False,True):
            cfg,pads=bundle(horizontal)
            plan=routing.Router(pads,[450,450],cfg=cfg).run()
            self.assertEqual(plan["vias"],[])
            self.assertEqual(plan["audit"]["corners"]["turns45"],8)
            self.assertEqual(plan["audit"]["matches"][0]["mode"],"fanout")
            self.assertEqual(plan["quality"]["pitchExceptions"],[])
            self.assertTrue(all(p["role"]=="fanout" for p in plan["paths"]))
            for i in (0,1):
                a,b=plan["lines"][3*i:3*i+3],plan["lines"][9-3*i:12-3*i]
                for l,r in zip(a,b):
                    k=2+int(horizontal)
                    self.assertEqual(l[k]+r[k],450)
                    self.assertEqual(l[k+2]+r[k+2],450)
                    self.assertEqual(l[5-k],r[5-k])
            # Shift one bend pair down. Endpoints, length and skew still match.
            changed=deepcopy(plan)
            k=2 if horizontal else 3
            x,y,z=changed["lines"][:3]
            x[k+2]+=10
            y[k]+=10
            y[k+2]+=10
            z[k]+=10
            with self.assertRaisesRegex(ValueError,"扇出"):
                copper.audit(changed,pads)

    def test_require_shape_pitch_and_skew(self):
        for key,value in (("endPitch",95),("endPitch",None),("maxSkew",1),("pitch",65)):
            cfg,pads=bundle()
            cfg["groups"][0][key]=value
            with self.assertRaises(ValueError):
                routing.Router(pads,[450,450],cfg=cfg).run()
        cfg,pads=bundle()
        pads[-1]["x"]-=20
        with self.assertRaisesRegex(ValueError,"中心对齐"):
            routing.Router(pads,[450,450],cfg=cfg).run()

    def test_obstacle_blocks_bundle(self):
        cfg,pads=bundle()
        cfg["keepouts"]=[[130,110,165,135]]
        with self.assertRaisesRegex(ValueError,"受阻"):
            routing.Router(pads,[450,450],cfg=cfg).run()

    def test_pair_not_relaxed(self):
        cfg,pads=bundle()
        cfg["nets"]={"A":{"class":"pair"}}
        with self.assertRaisesRegex(ValueError,"普通信号"):
            routing.Router(pads,[450,450],cfg=cfg)


class Cleanup(unittest.TestCase):
    def setUp(self):
        self.pads=[pad(n,x,y,i) for n,y in (("A",100),("B",260)) for i,x in enumerate((60,340))]
        self.plan=routing.Router(self.pads,[400,340]).run()
        self.plan["lines"]=[["A",1,60,100,90,100,7],["A",1,90,100,130,140,7],
                            ["A",1,130,140,200,140,7],["A",1,200,140,240,100,7],
                            ["A",1,240,100,340,100,7],["B",1,60,260,340,260,7]]
        self.plan["paths"]=[dict(net=n,role="trunk",count=count,first=start,width=7)
                            for n,start,count in (("A",0,5),("B",5,1))]
        self.plan.update(teardrops=[],bevels=bevels(self.plan["lines"],8))
        self.mask=lambda n,w:set()

    def test_shortcut_keeps_indices_and_original(self):
        new=polish(self.plan,self.pads,self.mask)
        self.assertEqual(len(new["lines"]),2)
        self.assertEqual(new["paths"][1]["first"],1)
        self.assertEqual(new["lines"][1][0],"B")
        self.assertEqual(self.plan["paths"][1]["first"],5)
        self.assertEqual(copper.audit(new,self.pads)["topology"],"connected")

    def test_keepout_prevents_shortcut(self):
        self.plan["keepouts"]=[[136,79,190,112]]
        new=polish(self.plan,self.pads,self.mask)
        copper.audit(new,self.pads)
        self.assertGreater(len(new["lines"]),2)

    def test_locks(self):
        for kind in ("clock","highSpeed","pair","sensitive","ground"):
            p=deepcopy(self.plan)
            p["rules"]["A"]["class"]=kind
            self.assertEqual(polish(p,self.pads,self.mask)["lines"],p["lines"])
        self.plan["paths"][0]["role"]="bypass"
        self.assertEqual(polish(self.plan,self.pads,self.mask)["lines"],self.plan["lines"])
        self.plan["paths"][0]["role"]="trunk"
        self.plan["rules"]["A"]["through"]=[[160,140]]
        new=polish(self.plan,self.pads,self.mask)
        self.assertTrue(any(copper.point_dist((160,140),l[2:4],l[4:6])<1e-5 for l in new["lines"]))

    def test_editor_splits_do_not_count_as_short_legs(self):
        self.assertEqual(short_spans([["a",1,0,0,5,0,7],["a",1,5,0,20,0,7]]),0)
        self.assertEqual(short_spans([["a",1,0,0,10,10,7]]),1)

    def test_density_is_not_bucketed_on_third_pass(self):
        pins=[pad(n,x,y,i) for n,y in (("A",80),("Z",400)) for i,x in enumerate((80,420))]
        pins.extend([pad("R",150,480,2),pad("R",350,480,3)])
        cfg=route_rules.load_rules()
        cfg["densityRadius"]=110
        p=routing.Router(pins,[500,550],cfg=cfg).candidate(2)
        self.assertGreater(p["priority"]["Z"]["density"],p["priority"]["A"]["density"])
        self.assertLess(p["order"].index("Z"),p["order"].index("A"))


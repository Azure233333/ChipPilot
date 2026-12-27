/* Parsing fixture only. No startup, clock or board support code supplied. */
#include "main.h"
int main(void)
{
    HAL_Init();
    SystemClock_Config();
    MX_GPIO_Init();
    /* USER CODE BEGIN 2 */
    /* USER CODE END 2 */
    while (1) {}
}

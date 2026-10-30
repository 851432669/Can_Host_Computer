#include "m95512.h"
#include "app_module_config.h"

static SPI_HandleTypeDef spi;

/* 功能：事务完成统一释放片选，避免失败后占住 SPI。
 * 上层：M95512Read/Status/WritePage；下层：HAL GPIO。 */
static void Select(uint8_t active)
{
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_12, active ? GPIO_PIN_RESET : GPIO_PIN_SET);
}

/* 功能：初始化 SPI2 模式0、8位、500kHz（当前 PCLK1=8MHz）。
 * 上层：PersistenceStart；下层：HAL SPI/GPIO；失败不进入 Error_Handler。 */
uint8_t M95512Start(void)
{
    GPIO_InitTypeDef gpio = {0};
    __HAL_RCC_SPI2_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_12, GPIO_PIN_SET);
    gpio.Pin = GPIO_PIN_12;
    gpio.Mode = GPIO_MODE_OUTPUT_PP;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(GPIOB, &gpio);
    gpio.Pin = GPIO_PIN_13 | GPIO_PIN_15;
    gpio.Mode = GPIO_MODE_AF_PP;
    HAL_GPIO_Init(GPIOB, &gpio);
    gpio.Pin = GPIO_PIN_14;
    gpio.Mode = GPIO_MODE_INPUT;
    gpio.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(GPIOB, &gpio);
    spi.Instance = SPI2;
    spi.Init.Mode = SPI_MODE_MASTER;
    spi.Init.Direction = SPI_DIRECTION_2LINES;
    spi.Init.DataSize = SPI_DATASIZE_8BIT;
    spi.Init.CLKPolarity = SPI_POLARITY_LOW;
    spi.Init.CLKPhase = SPI_PHASE_1EDGE;
    spi.Init.NSS = SPI_NSS_SOFT;
    spi.Init.BaudRatePrescaler = SPI_BAUDRATEPRESCALER_16;
    spi.Init.FirstBit = SPI_FIRSTBIT_MSB;
    spi.Init.TIMode = SPI_TIMODE_DISABLE;
    spi.Init.CRCCalculation = SPI_CRCCALCULATION_DISABLE;
    return HAL_SPI_Init(&spi) == HAL_OK;
}

/* 功能：读取状态寄存器，保留位异常时判为线路异常。
 * 上层：PersistenceTick；下层：HAL_SPI_TransmitReceive。 */
uint8_t M95512Status(uint8_t *status)
{
    uint8_t tx[2] = {0x05U, 0xFFU}, rx[2] = {0}, ok;
    Select(1U);
    ok = HAL_SPI_TransmitReceive(&spi, tx, rx, 2U, 2U) == HAL_OK;
    Select(0U);
    *status = rx[1];
    return ok && ((*status & 0x70U) == 0U);
}

/* 功能：有界读取，禁止地址回绕；SPI 无 ACK，成功不等于已证实存储器存在。
 * 上层：ParameterStore、PersistenceTick；下层：HAL SPI。 */
uint8_t M95512Read(uint16_t address, uint8_t *data, uint16_t count)
{
    uint8_t command[3] = {0x03U, (uint8_t)(address >> 8), (uint8_t)address}, ok;
    if (!count || (uint32_t)address + count > APP_EEPROM_SIZE)
        return 0U;
    Select(1U);
    ok = HAL_SPI_Transmit(&spi, command, 3U, 2U) == HAL_OK &&
         HAL_SPI_Receive(&spi, data, count, 5U) == HAL_OK;
    Select(0U);
    return ok;
}

/* 功能：发 WREN、验证 WEL 后提交单页写；跨页由服务拆分，写周期不在此等待。
 * 上层：PersistenceTick；下层：M95512Status、HAL SPI。 */
uint8_t M95512WritePage(uint16_t address, const uint8_t *data, uint16_t count)
{
    uint8_t status = 0U, enable = 0x06U, ok;
    uint8_t command[3] = {0x02U, (uint8_t)(address >> 8), (uint8_t)address};
    if (!count || count > APP_EEPROM_PAGE_SIZE ||
        (address % APP_EEPROM_PAGE_SIZE) + count > APP_EEPROM_PAGE_SIZE ||
        (uint32_t)address + count > APP_EEPROM_SIZE)
        return 0U;
    if (!M95512Status(&status) || (status & 1U))
        return 0U;
    Select(1U);
    ok = HAL_SPI_Transmit(&spi, &enable, 1U, 2U) == HAL_OK;
    Select(0U);
    if (!ok || !M95512Status(&status) || !(status & 2U))
        return 0U;
    Select(1U);
    ok = HAL_SPI_Transmit(&spi, command, 3U, 2U) == HAL_OK &&
         HAL_SPI_Transmit(&spi, (uint8_t *)data, count, 5U) == HAL_OK;
    Select(0U);
    return ok;
}

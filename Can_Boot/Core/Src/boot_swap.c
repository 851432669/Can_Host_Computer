#include "boot_swap.h"
#include "boot_config.h"
#include "stm32f1xx_hal.h"

/* 状态页和日志页分别保存“镜像生命周期”与“页面交换进度”，互不覆盖。 */
#define SWAP_STATE_PAGE       BOOT_RECORD_ADDRESS
#define SWAP_STATE_BACKUP     BOOT_RECORD_BACKUP_ADDRESS
#define SWAP_JOURNAL_PAGE     ROLLBACK_STATE_ADDRESS
#define SWAP_SCRATCH_PAGE     RESERVED_PAGE_ADDRESS
#define SWAP_STATE_PREFIX     0xB500U
#define SWAP_JOURNAL_PREFIX   0xC000U
#define SWAP_JOURNAL_HEADER   0xCC00U
#define SWAP_DIRECTION_BIT    0x0200U
#define SWAP_PAGE_SHIFT       3U
#define SWAP_STEP_MASK        0x0007U
#define SWAP_PAGE_COUNT       (APP_SLOT_SIZE / FLASH_PAGE_BYTES)

static uint8_t SwapErasePage(uint32_t address)
{
  FLASH_EraseInitTypeDef erase = {0};
  uint32_t page_error = 0U;
  erase.TypeErase = FLASH_TYPEERASE_PAGES;
  erase.PageAddress = address;
  erase.NbPages = 1U;
  HAL_FLASH_Unlock();
  if (HAL_FLASHEx_Erase(&erase, &page_error) != HAL_OK)
  {
    HAL_FLASH_Lock();
    return BOOT_SWAP_FLASH_ERROR;
  }
  HAL_FLASH_Lock();
  return BOOT_SWAP_OK;
}

static uint8_t SwapAppendHalfwordRecord(uint32_t page, uint16_t value)
{
  uint32_t address;
  uint16_t inverse = (uint16_t)~value;
  for (address = page; address < page + FLASH_PAGE_BYTES; address += 4U)
  {
    if ((*(const uint16_t *)address == 0xFFFFU) &&
        (*(const uint16_t *)(address + 2U) == 0xFFFFU))
    {
      HAL_FLASH_Unlock();
      if ((HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address, value) != HAL_OK) ||
          (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD, address + 2U, inverse) != HAL_OK))
      {
        HAL_FLASH_Lock();
        return BOOT_SWAP_FLASH_ERROR;
      }
      HAL_FLASH_Lock();
      return BOOT_SWAP_OK;
    }
  }
  return BOOT_SWAP_FLASH_ERROR;
}

static uint8_t SwapReadStatePage(uint32_t page, uint8_t *found)
{
  uint32_t address;
  uint8_t state = BOOT_IMAGE_STATE_EMPTY;
  *found = 0U;
  for (address = page; address < page + FLASH_PAGE_BYTES; address += 4U)
  {
    uint16_t value = *(const uint16_t *)address;
    uint16_t inverse = *(const uint16_t *)(address + 2U);
    if (((value & 0xFFF0U) == SWAP_STATE_PREFIX) &&
        ((uint16_t)~value == inverse))
    {
      state = (uint8_t)(value & 0x000FU);
      *found = 1U;
    }
  }
  return state;
}

uint8_t BootSwapStateIsInitialized(void)
{
  uint8_t found;
  (void)SwapReadStatePage(SWAP_STATE_BACKUP, &found);
  if (found) return 1U;
  (void)SwapReadStatePage(SWAP_STATE_PAGE, &found);
  return found;
}

uint8_t BootSwapReadState(void)
{
  uint8_t found;
  uint8_t state = SwapReadStatePage(SWAP_STATE_BACKUP, &found);
  if (found) return state;
  return SwapReadStatePage(SWAP_STATE_PAGE, &found);
}

uint8_t BootSwapAppendState(uint8_t state)
{
  if ((state == BOOT_IMAGE_STATE_EMPTY) ||
      (state > BOOT_IMAGE_STATE_MIGRATION_TESTING))
    return BOOT_SWAP_FLASH_ERROR;
  {
    uint16_t value = (uint16_t)(SWAP_STATE_PREFIX | state);
    uint8_t status = SwapAppendHalfwordRecord(SWAP_STATE_PAGE, value);
    uint32_t address;
    uint8_t has_free_record = 0U;
    if (status == BOOT_SWAP_OK)
    {
      for (address = SWAP_STATE_PAGE;
           address < SWAP_STATE_PAGE + FLASH_PAGE_BYTES; address += 4U)
      {
        if ((*(const uint16_t *)address == 0xFFFFU) &&
            (*(const uint16_t *)(address + 2U) == 0xFFFFU))
        {
          has_free_record = 1U;
          break;
        }
      }
      if (has_free_record)
        return status;
      /* 刚好写满时也立即压缩，保证App始终至少有一个CONFIRM记录槽。 */
    }
    else
    {
      for (address = SWAP_STATE_PAGE;
           address < SWAP_STATE_PAGE + FLASH_PAGE_BYTES; address += 4U)
        if ((*(const uint16_t *)address == 0xFFFFU) &&
            (*(const uint16_t *)(address + 2U) == 0xFFFFU))
          return status;
    }

    /* 状态页满时先把“新状态”写入备份页。读取逻辑始终优先备份，因此主页面
     * 擦除或重建期间掉电也不会退回旧状态。 */
    status = SwapErasePage(SWAP_STATE_BACKUP);
    if (status == BOOT_SWAP_OK)
      status = SwapAppendHalfwordRecord(SWAP_STATE_BACKUP, value);
    if (status == BOOT_SWAP_OK)
      status = SwapErasePage(SWAP_STATE_PAGE);
    if (status == BOOT_SWAP_OK)
      status = SwapAppendHalfwordRecord(SWAP_STATE_PAGE, value);
    if (status == BOOT_SWAP_OK)
      (void)SwapErasePage(SWAP_STATE_BACKUP);
    return status;
  }
}

uint8_t BootSwapInitialize(uint8_t legacy_active_slot,
                           uint8_t primary_valid,
                           uint8_t legacy_secondary_valid)
{
  uint8_t initial_state;
  uint8_t status;

  if (BootSwapStateIsInitialized())
    return BOOT_SWAP_OK;

  /* 先在旧启动记录仍存在时由调用者读出活动槽，然后才重建本页。旧 B 固件
   * 仍按 B 地址链接，首次升级必须走迁移路径，不能参与普通 Swap。 */
  if ((legacy_active_slot == 1U) && legacy_secondary_valid)
    initial_state = BOOT_IMAGE_STATE_LEGACY_B;
  else if (primary_valid)
    initial_state = BOOT_IMAGE_STATE_CONFIRMED_NO_BACKUP;
  else
    initial_state = BOOT_IMAGE_STATE_LEGACY_A;

  status = SwapErasePage(SWAP_STATE_PAGE);
  if (status != BOOT_SWAP_OK)
    return status;
  return BootSwapAppendState(initial_state);
}

uint8_t BootSwapNormalizeState(void)
{
  uint8_t found;
  uint8_t state = SwapReadStatePage(SWAP_STATE_BACKUP, &found);
  uint8_t status;
  uint16_t value;
  if (!found)
    return BOOT_SWAP_OK;

  /* 状态页压缩若在清除备份前掉电，先完成归一化再允许App运行。否则App写入
   * 主页面的CONFIRM可能被读取优先级更高的旧备份状态遮蔽。 */
  value = (uint16_t)(SWAP_STATE_PREFIX | state);
  status = SwapErasePage(SWAP_STATE_PAGE);
  if (status == BOOT_SWAP_OK)
    status = SwapAppendHalfwordRecord(SWAP_STATE_PAGE, value);
  if (status == BOOT_SWAP_OK)
    status = SwapErasePage(SWAP_STATE_BACKUP);
  return status;
}

static uint8_t SwapCopyPage(uint32_t source, uint32_t destination)
{
  uint32_t offset;
  uint16_t value;
  uint8_t status = SwapErasePage(destination);
  if (status != BOOT_SWAP_OK)
    return status;

  HAL_FLASH_Unlock();
  for (offset = 0U; offset < FLASH_PAGE_BYTES; offset += 2U)
  {
    value = *(const uint16_t *)(source + offset);
    if ((value != 0xFFFFU) &&
        (HAL_FLASH_Program(FLASH_TYPEPROGRAM_HALFWORD,
                           destination + offset, value) != HAL_OK))
    {
      HAL_FLASH_Lock();
      return BOOT_SWAP_FLASH_ERROR;
    }
  }
  HAL_FLASH_Lock();

  /* 每一步写入后逐半字核对。只有核对成功才提交 Step 记录。 */
  for (offset = 0U; offset < FLASH_PAGE_BYTES; offset += 2U)
    if (*(const uint16_t *)(source + offset) !=
        *(const uint16_t *)(destination + offset))
      return BOOT_SWAP_FLASH_ERROR;
  return BOOT_SWAP_OK;
}

static uint16_t SwapJournalValue(uint8_t page, uint8_t step, uint8_t reverting)
{
  return (uint16_t)(SWAP_JOURNAL_PREFIX |
                    (reverting ? SWAP_DIRECTION_BIT : 0U) |
                    ((uint16_t)page << SWAP_PAGE_SHIFT) |
                    step);
}

static uint8_t SwapReadProgress(uint8_t reverting,
                                uint8_t *page_out,
                                uint8_t *step_out)
{
  uint32_t address;
  uint8_t header_found = 0U;
  uint8_t page = 0U;
  uint8_t step = 0U;
  uint16_t expected_header = (uint16_t)(SWAP_JOURNAL_HEADER |
                                        (reverting ? SWAP_DIRECTION_BIT : 0U));

  for (address = SWAP_JOURNAL_PAGE;
       address < SWAP_JOURNAL_PAGE + FLASH_PAGE_BYTES; address += 4U)
  {
    uint16_t value = *(const uint16_t *)address;
    uint16_t inverse = *(const uint16_t *)(address + 2U);
    if ((value == 0xFFFFU) && (inverse == 0xFFFFU))
      break;
    if ((uint16_t)~value != inverse)
      break;
    if (value == expected_header)
    {
      header_found = 1U;
      continue;
    }
    if (header_found && ((value & 0xFC00U) == SWAP_JOURNAL_PREFIX) &&
        (((value & SWAP_DIRECTION_BIT) != 0U) == (reverting != 0U)))
    {
      page = (uint8_t)((value >> SWAP_PAGE_SHIFT) & 0x3FU);
      step = (uint8_t)(value & SWAP_STEP_MASK);
      if ((page >= SWAP_PAGE_COUNT) || (step < 1U) || (step > 3U))
        break;
    }
  }
  *page_out = page;
  *step_out = step;
  return header_found;
}

uint8_t BootSwapClearJournal(void)
{
  return SwapErasePage(SWAP_JOURNAL_PAGE);
}

uint8_t BootSwapRun(uint8_t reverting)
{
  uint8_t page;
  uint8_t step;
  uint8_t status;
  uint32_t primary;
  uint32_t secondary;

  if (!SwapReadProgress(reverting, &page, &step))
  {
    status = BootSwapClearJournal();
    if (status != BOOT_SWAP_OK)
      return status;
    status = SwapAppendHalfwordRecord(
        SWAP_JOURNAL_PAGE,
        (uint16_t)(SWAP_JOURNAL_HEADER |
                   (reverting ? SWAP_DIRECTION_BIT : 0U)));
    if (status != BOOT_SWAP_OK)
      return status;
    page = 0U;
    step = 0U;
  }
  else if (step == 3U)
  {
    ++page;
    step = 0U;
  }

  while (page < SWAP_PAGE_COUNT)
  {
    primary = APP_PRIMARY_ADDRESS + ((uint32_t)page * FLASH_PAGE_BYTES);
    secondary = APP_SECONDARY_ADDRESS + ((uint32_t)page * FLASH_PAGE_BYTES);

    if (step < 1U)
    {
      status = SwapCopyPage(primary, SWAP_SCRATCH_PAGE);
      if (status != BOOT_SWAP_OK) return status;
      status = SwapAppendHalfwordRecord(
          SWAP_JOURNAL_PAGE, SwapJournalValue(page, 1U, reverting));
      if (status != BOOT_SWAP_OK) return status;
      step = 1U;
    }
    if (step < 2U)
    {
      status = SwapCopyPage(secondary, primary);
      if (status != BOOT_SWAP_OK) return status;
      status = SwapAppendHalfwordRecord(
          SWAP_JOURNAL_PAGE, SwapJournalValue(page, 2U, reverting));
      if (status != BOOT_SWAP_OK) return status;
      step = 2U;
    }
    if (step < 3U)
    {
      status = SwapCopyPage(SWAP_SCRATCH_PAGE, secondary);
      if (status != BOOT_SWAP_OK) return status;
      status = SwapAppendHalfwordRecord(
          SWAP_JOURNAL_PAGE, SwapJournalValue(page, 3U, reverting));
      if (status != BOOT_SWAP_OK) return status;
    }
    ++page;
    step = 0U;
  }
  return BOOT_SWAP_OK;
}

# Primary/Secondary Swap 升级说明

## 1. 固件与分区

- Boot可执行区：`0x08000000~0x08007BFF`，31 KiB。
- 镜像状态页：`0x08007C00~0x08007FFF`，1 KiB。
- Primary：`0x08008000~0x08012FFF`，44 KiB，是App唯一运行地址。
- Secondary：`0x08013000~0x0801DFFF`，44 KiB，只保存待升级或上一版本。
- 参数区：`0x0801E000~0x0801FFFF`，包含安全参数、下载断点、Swap日志和Scratch页。

App工程现在只有 `CAN_App_Primary` Target。BIN和HEX都按`0x08008000`
链接；上位机查询到的物理下载地址通常是Secondary，但不再要求准备A/B两个文件。

## 2. 下载阶段掉电续传

CAN数据帧仍每包携带4字节密文。Boot每完成256包，即1 KiB Chunk，向
`0x0801EC00`追加一条记录：

- 已提交字节数；
- 下一CAN包序号及其反码；
- 当前Chunk的CRC32。

复位后只恢复序号反码正确、Chunk CRC与Flash内容一致的最后记录。未满1 KiB
的部分从Chunk开头重发；相同半字允许幂等重放。全部下载完成后继续执行
HMAC-SHA256、整幅CRC32和Primary向量表校验。

## 3. Swap阶段掉电恢复

每个1 KiB页面执行三个可重入Step：

1. `Primary Page -> Scratch`；
2. `Secondary Page -> Primary`；
3. `Scratch -> Secondary Page`。

每一步写完并逐半字校验后，才向`0x0801F400`追加Page+Step及反码。任何位置
掉电后，Boot都从最后提交的Step继续；正在写入的目标页可以安全擦除并重做。
Swap完成后新Primary进入`TESTING`。

## 4. 确认和回滚

App完成时钟、GPIO和CAN初始化并稳定运行3秒后调用确认逻辑，把`TESTING`
提交为`CONFIRMED`。如果App在确认前发生HardFault、看门狗复位或掉电，Boot
下次启动进入`REVERTING`，使用同一Page+Step算法反向交换，恢复老版本。
上位机在收到`CMD_FINISH`后还会等待CONFIRM并核对App版本；只有二者都成功，
本地和服务器烧录记录才写为成功。

管理员上位机的原“App切换”改为“回滚上一版本”。只有Secondary包含合法的
上一Primary镜像时Boot才允许回滚；下载失败或Secondary被部分覆盖时会拒绝。

## 5. 旧A/B设备迁移

- 当前运行旧App A：第一次新升级写Secondary，然后正常Swap。
- 当前运行旧App B：第一次新升级直接写空闲Primary；新App确认前发生复位时，
  Boot仍跳回旧B。确认完成后，后续升级全部进入标准Swap流程。
- 全新空片：先烧Boot，再通过上位机烧录唯一的`CAN_App_Primary.bin/.hex`。

## 6. 上位机与云端兼容

- PEAK/ZLG、CAN通道和波特率选择不变。
- AES-128-CTR、HMAC-SHA256、BIN/HEX、CAN分包和本地/云端烧录记录保留。
- GUI显示Primary、Secondary、交换、试运行和回滚状态，不再依赖固件文件名判断A/B。
- 云端旧`source_slot/target_slot`字段保持可空，Swap策略写入
  `hardware_info.upgrade_strategy=PRIMARY_SECONDARY_SWAP`，旧数据库无需迁移。

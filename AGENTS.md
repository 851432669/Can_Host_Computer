# 桌面软件发布约定

- Local、Cloud 上位机、CanAuditViewer 统一使用根目录 VERSION 的软件版本。
- 修复问题：patch；小功能：minor 并清零 patch；大更新：major 并清零 minor/patch。
- STM32 App 固件版本独立，不跟随桌面软件版本变更。
- 发布前通过 Tools/ReleaseManager/cli.py prepare 升级版本并记录 CHANGELOG。
- 经用户授权发布后，运行 release 完成回归、白名单源码提交、构建、校验及 vX.Y.Z 附注标签。
- 不推送远端，不覆盖已有版本或标签；不提交私钥、用户数据、EXE、构建缓存。
- 保留用户已有的其他暂存项。服务器及固件不纳入当前桌面源码发布范围。
- 新功能尽量分层、单文件不超过 200 行；中文注释说明功能及调用关系。

# Qt 开场素材与配色

两版共享同一套高清原素材和矢量字标，运行时只依赖现有 PyQt6。

- 默认配色：银灰电蓝 `silver_electric_blue`。
- 另一套配色：冰蓝白 `ice_blue_white`。
- 配色来自现有 `gui_settings.ini` 的 `appearance/opening_palette`；不配置或值无效时使用默认。代码只读取该项，不改写用户设置，也不增加启动选择窗口。

例如在 INI 中选择银灰电蓝：

```ini
[appearance]
opening_palette=silver_electric_blue
```

文件位置沿用各客户端 `gui_settings_path()`：支持既有 `CAN_UPGRADE_DATA_DIR`，默认在 `%LOCALAPPDATA%/STM32CANUpgrade/data/gui_settings.ini`。此处不修改认证或凭据设置。

`app/gui/opening_palette.py` 定义四类颜色；`opening_lighting.py` 使用原品牌轮廓的贝塞尔路径，实时矢量绘制浅银蓝起始材质、原色渐变受光及细边缘，只保留低强度缓存柔光。主体不再依赖412px PNG放大，不绘制黑色剪影。入场沿用原 5040ms 时钟和原有 smoothstep，不改线段、上色与字标揭示时序。自然结束增加 800ms CSS ease-in-out 的极光回落/主体淡出，再以原有 200ms 交接显露工作台。点击或键盘跳过直接进入 200ms 交接。

Windows 登录交接先准备目标窗口首帧，完整绘制后恢复目标窗口原透明度，再关闭登录页。原生句柄、居中尺寸与标题栏恢复机制保持；不额外显示加载窗口。

管理员登录时的小框根因是烧录页回滚按钮尚未设置父控件就调用setVisible(True)。当前所有操作按钮创建时就归属于actions容器，并在加入布局后应用原权限。此前临时添加的DWM cloak和主窗口构造参数已撤回；相关角色构造回归见tests/test_construction_visibility.py。

调整背景或极光颜色后，在仓库根目录运行：

```powershell
python Tools/OpeningAnimation/build_assets.py
```

此工具仅离线制作素材，需要 Pillow 和 PyQt6；不执行打包或发布。工具从既有 `opening_frames.dat` 保留的原始 `background.png`、`logo.png` 生成两套同尺寸极光图与 Logo 轮廓/柔光。`logo_outline.py` 按品牌四个色块追踪外边界、简化并转为三次曲线，生成 `logo.json`，同步写入 Local/Cloud 两版资源包。轮廓与原Alpha的交并比回归要求大于98%；客户端无需 Pillow 或视频解码器。

验证命令，在各客户端目录分别执行：

```powershell
python -m unittest discover -s tests -p 'test_opening*.py' -q
```

Windows 标题栏和同句柄回归需设置 `QT_QPA_PLATFORM=windows`；`offscreen` 下自动跳过原生非客户区测试。

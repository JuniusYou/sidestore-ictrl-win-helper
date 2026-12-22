# SideStore + iCTRL + Fish Pocket Windows 辅助工具与排错手册（iOS 26.4+ / iOS 27）

[English Documentation (README.md)](./README.md)

面向 Windows 用户的轻量 USB 辅助脚本与踩坑排查手册，用于在不依赖 Mac、App Store 已下架 LocalDevVPN、且电脑与手机**不在同一 Wi-Fi**的条件下，打通 **SideStore（Nightly）+ WireGuard / EMProxy + iCTRL + Fish Pocket**。

## 实测环境

- **电脑端**：Windows 10/11 台式机（纯有线网，无无线网卡）
- **手机端**：iPhone，系统 **iOS 27.2.1**
- **实测跑通版本**：
  - Apple iTunes `12.13.12.3`（解包安装其中的 `AppleMobileDeviceSupport64.msi`）
  - [nab138/iloader](https://github.com/nab138/iloader) `v2.4.5`
  - SideStore Nightly（带内置 EMProxy WireGuard Server 的 `0.7` 系列）
  - [OpenMinis/iCTRL](https://github.com/OpenMinis/iCTRL) `v1.98.16`（`iCTRL.ipa` + `iCTRLUITests-Runner.ipa`）
  - `pymobiledevice3` `11.80.1`（Python 3.11）

> 本仓库不直接托管第三方 `.ipa` 安装包，也不包含任何个人配对文件，请从上方开源项目原址下载对应版本。

## 国内同版本备用镜像（百度网盘）

如果国内环境无法顺畅下载 GitHub Releases，可以直接取这份实测同版本备用包（`SideStore_iCTRL_Windows备用包_iOS27实测版.zip`，约 47 MB，内含 `AppleMobileDeviceSupport64.msi`、`iloader-windows-x64.exe`、`iCTRL.ipa`、`iCTRLUITests-Runner.ipa`、本仓库脚本与 `SideStore.conf`，附 `使用说明与SHA256校验.txt`，不含任何个人 `.plist` 配对文件）：

- 链接：https://pan.baidu.com/s/1Wn9HgCrolIh7vGtgkDm0LQ?pwd=37x3
- 提取码：`37x3`

> 所有二进制安装包均来自上游官方发布页原包，未做任何修改；脚本与排查表以本仓库最新版本为准。

## `helper.py` 解决哪三个具体问题

1. **Windows 环境预检（`check`）**：检测 `Apple Mobile Device Service` 服务、`usbmuxd` 端口（`127.0.0.1:27015`）、USB 是否识别到 iPhone，以及 `Downloads` 目录是否为 NTFS 软链接（提前拦截 Windows Installer 报错 `1620`）。
2. **内存拆分配对文件（`split-pairing`）**：解决 iOS 27 + SideStore Nightly 导入配对文件报 `The pairing file format is ambiguous` 的问题。通过 USB 读取 SideStore 目录中的混杂配对文件，在内存中仅提取 4 个 RemoteRP 键（`public_key`、`private_key`、`identifier`、`alt_irk`）写回 `RP-only.plist`，同时生成干净的 10 键 Lockdown 文件，**全程不在电脑硬盘落盘私钥**。
3. **纯 USB 推送文件（`push`）**：不依赖同一 Wi-Fi，直接通过 USB 把 `SideStore.conf`、`iCTRL.ipa`、`iCTRLUITests-Runner.ipa` 推入手机「我的 iPhone › SideStore」目录。

## 快速上手（Windows）

```powershell
pip install pymobiledevice3

# 1. 预检 Windows 驱动、软链接与 USB 设备识别
python helper.py check

# 2. 用 iLoader 装完 SideStore (Nightly) 并写入配对文件后，
#    经 USB 内存拆分配对文件，解决 ambiguous 报错
python helper.py split-pairing

# 3. 经 USB 推送 SideStore.conf 和下载好的两个 iCTRL 安装包
python helper.py push .\SideStore.conf .\iCTRL.ipa .\iCTRLUITests-Runner.ipa
```

不习惯命令行也可以直接双击 `run.bat`，按菜单序号操作。

## WireGuard + EMProxy 配置（替代已下架的 LocalDevVPN）

App Store 已下架 LocalDevVPN，新版 SideStore 自带 **EMProxy (WireGuard) Server**（监听本机 `127.0.0.1:51820`），只需搭配官方 WireGuard App 建立本地回环：

1. App Store 安装官方 **WireGuard**，导入本仓库根目录的 [`SideStore.conf`](./SideStore.conf)（不要自己写 `ListenPort = 51820` 或 `Address = 10.7.0.1/32` 的自环配置）。
2. 打开 **SideStore**：
   - 进入 `Settings -> Advanced -> User Customizations -> EMPROXY & WIREGUARD`，打开 **EMProxy (WireGuard) Server**，弹窗点 **Restart Now** 重启。
   - 进入 `Settings -> Connection Config`，打开 **Use Local VPN**，填写 `Device IP = 10.7.0.1`、`RemotePair Port = 49152`（注意不是 `51820`），点右上角 **Confirm**。
3. 在 WireGuard 中打开隧道开关（iOS 同一时间只能运行一个系统 VPN，先关闭其他代理软件）。
4. 回到 SideStore `Connection Config`，确认 `Tunnel IP = 10.7.0.10`、`Device IP = 10.7.0.1`、`Active = Yes`。

## 安装 iCTRL 并验证连通

1. 在 SideStore `My Apps` 点右上角 `+`，**先装 `iCTRLUITests-Runner.ipa`，再装 `iCTRL.ipa`**（免费 Apple ID 最多 3 个 App：SideStore + iCTRL + Runner 正好占满）。
   - 不要用 iLoader 直接装 Runner（会报 `Invalid bundle`）。
   - 不要单独点桌面上的 Runner 图标（直接打开闪退属于正常现象，必须由 iCTRL 本体拉起）。
2. 打开 **iCTRL** → 进入「挂载 DDI」：
   - 配对文件选择 `RP-only.plist`（或干净的 `PairingFile_RemoteRP.plist`，约 501 字节），**不要选**约 10 KB 的 `PairingFile_Lockdown.plist`。
   - 点「下载镜像文件」并挂载 DDI（iOS 26.4+ 重启后自动保留，下次系统更新前无需重挂）。
3. 回到 iCTRL 点「启动服务」，首次弹出配对通知时**长按通知 → 点允许**。
4. 浏览器访问 `http://127.0.0.1:8200/whoami` 返回设备 JSON，且 Fish Pocket 的「操控手机」状态显示运行中即完成。

## 实测验证截图（iOS 27.2.1）

| SideStore 连接配置 | 已安装 iCTRL 与 Runner | Fish Pocket 操控手机运行中 |
| :---: | :---: | :---: |
| <img src="./assets/sidestore-connection-config.jpg" width="240" alt="SideStore Connection Config" /> | <img src="./assets/ictrl-icons.jpg" width="240" alt="iCTRL 与 Runner 图标" /> | <img src="./assets/fishpocket-ictrl-running.jpg" width="240" alt="Fish Pocket iCTRL 运行中" /> |
| `Use Local VPN` 开启、`Device IP = 10.7.0.1`、`RemotePair Port = 49152`、`Active = Yes`、WireGuard `Bind Port = 51820` | 经 SideStore 装好两个 App（不要单独点右侧 Runner 图标） | Fish Pocket 显示 `iCTRL 服务 · 运行中` |

## 高频踩坑速查

| 现象 | 根因 | 处理办法 |
| :--- | :--- | :--- |
| 安装 `AppleMobileDeviceSupport64.msi` 报 **错误 1620** | `Downloads` 目录是指向其他盘的 NTFS 软链接，`msiexec` 拒读 | 把 `.msi` 复制到真实路径 `%LOCALAPPDATA%\Temp` 再运行；iLoader 改用 NSIS `.exe` 安装包 |
| 装完 iTunes 仍识别不到 iPhone | 缺少 `Apple Mobile Device Service` 服务，或用了纯充电线 | 用 7-Zip 从 `iTunes64Setup.exe` 解出 `AppleMobileDeviceSupport64.msi` 单独安装，确认服务为 `RUNNING`，换支持数据传输的线 |
| iLoader 第 3 步 `Place Pairing File` 报 `device socket io failed` | 下载 SideStore（约 29 MB）耗时较长，期间手机自动锁屏 | 无需重装 SideStore；解锁手机后在 iLoader 点 `Manage Pairing File (Ctrl+P) -> Place` 单独补写 |
| SideStore 导入配对文件报 `The pairing file format is ambiguous` | iLoader 把 Lockdown 和 RemoteRP 字段混写在了同一份 `.plist` 中 | 运行 `python helper.py split-pairing`，手机端改选 `RP-only.plist` |
| SideStore 登录报 **HTTP 401 / 503** | 本机 `On-Device Anisette` 失效，或切换远程节点后客户端头未同步 | 关掉 `On-Device Anisette`，选可用 Anisette 节点并关掉自动轮换；进 `Anisette Client Configuration`（不是下面的 `SideSign Client Configuration`）同步保存；执行 `Reset adi.pb`（勾选保留 Header）后强退重启 SideStore |
| WireGuard 已连上（已发 1.30 KiB 无回包），SideStore 仍 `Active = No` | 没开 EMProxy Server、`RemotePair Port` 错填了 `51820` 或用了自制配置 | 开启 `EMProxy (WireGuard) Server` 并 Restart Now，端口改回 `49152`，导入本仓库的 [`SideStore.conf`](./SideStore.conf) |
| 7 天后 iCTRL 无法启动 | 免费 Apple ID 签名 7 天过期 | 打开 WireGuard 隧道，解锁手机后进 SideStore `My Apps` 手动刷新 |

## 安全边界提醒

- **切勿公开或提交任何 `.plist` 配对文件**：其中包含设备证书、私钥与 UDID。
- 本机配合 Fish Pocket 使用时（`127.0.0.1:8200`），保持关闭 iCTRL 的**远程访问**和**近场发现**。
- WireGuard 本地隧道只在挂载 DDI 和 SideStore 安装/续签时需要；iCTRL 启动后可切回日常 VPN。

## License

MIT

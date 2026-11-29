# CL 创造启动器 · 发布清单

> 这份文件记录所有发布渠道和步骤，**正式版 1.0.0 发布时逐条执行**。
> 最后更新：2026-11-29（Beta 首发后）

---

## 一、发布渠道（全部要更新）

| 渠道 | 地址 | 备注 |
|---|---|---|
| **GitHub 仓库** | https://github.com/Kdiandenpao/Creation-Launcher | 源码 + README，主要面向开发者 |
| **123 云盘** | https://1834946123.share.123pan.cn/123pan/1BxoTd-vKLCh?pwd=0tA2 | 提取码 `0tA2`，主下载 |
| **蓝奏云** | https://wwbqh.lanzouc.com/iGuB94hrw5de | 提取码 `ex9d`，备用下载 |
| 本地产物目录 | `D:\CL-Launcher\dist`、`D:\CL-Launcher\exports` | exe / 安装包 / 源码备份 |

> ⚠️ 123 云盘和蓝奏云的文件可以**直接覆盖更新**（保持同一分享链接不变）。
> 如果网盘不让覆盖，就上传新文件，**然后把 README 里的链接一起换掉**。

---

## 二、1.0.0 发布时要做的事（按顺序）

### 1. 改版本号
- [ ] `ui.py` 里 `APP_VERSION = "Beta"` → `"1.0.0"`
- [ ] README 标题里的「Beta」→「1.0.0」
- [ ] PROGRESS.md 顶部版本号

### 2. 打包
- [ ] 确认 `ui.py` / 所有模块语法：`python -m py_compile ui.py`
- [ ] 重新打包 exe（PyInstaller，含全部 hidden-import，见下方命令）
- [ ] 重建安装包（`_make_installer.py`）
- [ ] 生成源码备份（`_backup.py`）
- [ ] **实测 exe 能启动**（双击 dist 里的 exe）

### 3. 整理分发文件夹
- [ ] 更新 `D:\CL启动器` 文件夹里的安装包和说明
- [ ] 重新打成 `D:\CL启动器-1.0.0-完整包.zip`
- [ ] 检查里面**没有任何账号文件**（account*.json / config.json）

### 4. 上传网盘
- [ ] 123 云盘：替换/上传新 zip，确认分享链接还能用
- [ ] 蓝奏云：替换/上传新 zip，确认提取码
- [ ] 两个链接都实测能打开（HTTP 200）

### 5. 更新 GitHub
- [ ] README 里的版本号、下载链接、更新说明
- [ ] 更新 `PROGRESS.md`
- [ ] `git add -A && git commit -m "release: 1.0.0" && git push`（自动签名）
- [ ] 检查 GitHub 上提交显示 Verified

### 6. 发更新通知
- [ ] 启动器 → 设置 → 发布更新通知
- [ ] 密码：`363835`
- [ ] 版本号填 `1.0.0`
- [ ] 下载链接填 123 云盘地址
- [ ] 更新说明写本次主要变化
- [ ] 发布后自己重启启动器验证能收到提示

---

## 三、常用命令速查

### 打包 exe
```powershell
$py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
Set-Location "D:\CL-Launcher"
& $py -m PyInstaller --noconfirm --onefile --windowed `
  --name "CL-创造启动器" --icon "D:\CL-Launcher\icon.ico" `
  --add-data "D:\CL-Launcher\icon.png;." --add-data "D:\CL-Launcher\icon.ico;." `
  --add-data "D:\CL-Launcher\start.html;." `
  --collect-all customtkinter --collect-all tkinterdnd2 `
  --hidden-import PIL._tkinter_finder --hidden-import psutil `
  --hidden-import login_window --hidden-import browser_window `
  --hidden-import crop_dialog --hidden-import apppaths `
  --hidden-import qrcode --hidden-import verify --hidden-import splash `
  --hidden-import netutil --hidden-import ipinfo --hidden-import sysinfo `
  --hidden-import auth3rd --hidden-import sunrise --hidden-import sunrise_cli `
  --hidden-import modinfo --hidden-import feedback --hidden-import autoreply `
  --hidden-import tunnel --hidden-import rooms --hidden-import nat `
  --hidden-import java_dl --hidden-import machineid `
  "D:\CL-Launcher\ui.py"
```

### 安装包 + 备份
```powershell
& $py _make_installer.py
& $py _backup.py
```

### 推 GitHub
```powershell
$env:Path = "C:\Program Files\Git\usr\bin;C:\Program Files\Git\cmd;" + $env:Path
Set-Location "D:\CL-Launcher"
git add -A
git commit -m "release: 1.0.0"
git push
```

---

## 四、发布前安全检查（必做）

- [ ] `account_msa.json` / `account_3rd.json` **不在**分发包里
- [ ] `config.json` **不在**分发包里
- [ ] 截图里的账号名已打码
- [ ] `git status` 里没有账号文件
- [ ] 分发 zip 里没有 `.git` 目录

---

## 五、其他备忘

| 项 | 值 |
|---|---|
| 管理员密码（发布更新用） | `363835` |
| 机器指纹（授权机器） | 起始 `345a762e` |
| SSH 密钥 | `~/.ssh/id_ed25519_github`（已加 GitHub，认证 + 签名）|
| 提交签名 | SSH 签名，GitHub 显示 Verified |
| 开源协议 | GPL-3.0 |
| 项目目录 | `D:\CL-Launcher` |
| 分发目录 | `D:\CL启动器` |

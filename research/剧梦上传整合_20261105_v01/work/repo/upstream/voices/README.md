# 剧梦音色上传与人物绑定工具（可分享版 v1）

适用：Windows + Python 3.10 或更高版本。仅使用 Python 标准库，不依赖 Dreama.exe，也不是独立 EXE。

本工具分两件事：

1. 把本地 WAV/MP3 原文件上传为剧梦自定义音色卡。
2. 按 `assetId + 人物卡精确全名` 把已确认音色绑定到人物卡。

上传和绑定可以分开运行。工具不生成、克隆或修改声音，不调用生图/生视频，不修改图片素材。音频原字节不压缩、不转码、不覆盖。本工具只供上传本人拥有或已获明确授权的音频，不应用于冒充他人或未经许可复制真实人物声音。

## 给同事的使用方法

1. 解压整个 ZIP 到本地可写文件夹，不要在压缩包窗口中直接运行。
2. 双击 `run_voice_tool.cmd`。首次运行会生成并打开 `config.json` 和 `voices.csv`。
3. 填好两个文件后再次运行。选择 `UPLOAD`、`BIND` 或 `ALL`，再输入 `CONFIRM`。
4. 粘贴操作者自己的剧梦登录令牌。输入不回显，也不写入配置、日志或回执。

需要 Python 3.10+：[Python Windows 下载页](https://www.python.org/downloads/windows/)。

## config.json

| 字段 | 填写方式 |
| --- | --- |
| `project_id` | 目标剧梦项目真实整数 ID，不能填剧集 ID或旧项目 ID |
| `source_dir` | WAV/MP3 所在文件夹；Windows 路径推荐写成 `D:/素材/音色` |
| `manifest` | 默认 `voices.csv`；相对路径以工具目录为基准 |
| `use_system_proxy` | 默认 `false` 直连；确实需要系统代理时才改为 `true` |

配置文件严禁加入 `token`、JWT、密码或 Cookie；出现额外字段会直接阻塞。

## voices.csv

四列表头不能改名：

```csv
voice_name,audio_file,target_asset_ids,target_asset_names
沈栖梧音色,沈栖梧.wav,49326;49377,沈栖梧-日常服;沈栖梧-礼服
旁白音色,旁白.mp3,,
```

- `voice_name`：创建在“我的音色”中的名称。同名音色会继续比对远端音频 SHA-256；同名且内容完全一致时复用，不重复创建。
- `audio_file`：相对于 `source_dir` 的 WAV/MP3 文件。禁止使用 `..` 跳出音频目录。
- `target_asset_ids`：人物素材卡 ID。一个音色绑定多张换装卡时用英文分号 `;` 分隔。
- `target_asset_names`：与 ID 一一对应的平台精确全名，顺序和数量必须一致。工具会现场回读，不做模糊匹配。
- 只上传不绑定：最后两列同时留空。

同一份清单中，音色名不能重复，同一人物卡 ID 也不能分配给两个音色。CSV 含逗号的字段请使用标准双引号包裹。

## 三种操作

- `UPLOAD`：仅上传音频并创建/复用音色卡，不动人物卡。
- `BIND`：仅绑定。要求当前回执已经记录该音色的有效 `voiceId`。
- `ALL`：先上传/复用，再绑定。

绑定有两道保护：人物卡 `assetId` 和精确全名必须同时匹配；人物卡已经绑定其他 `voiceId` 时只报告冲突，**不会覆盖**。如确实要换音色，请先由项目负责人核对并处理旧绑定，本工具 v1 不提供强制覆盖开关。

## 命令行用法

```powershell
# 纯本地预览：不读取令牌、不联网、不上传、不绑定
py -3 -B voice_tool.py --config config.json --dry-run

# 交互式上传
py -3 -B voice_tool.py --config config.json --phase upload --interactive

# 交互式绑定
py -3 -B voice_tool.py --config config.json --phase bind --interactive

# 明确批准后一次完成上传与绑定
py -3 -B voice_tool.py --config config.json --phase all --yes
```

无头执行时，只能由安全运行环境给当前进程提供 `DREAMA_TOKEN`；不要把令牌放进命令文本、脚本、配置或聊天记录。普通同事使用双击启动器即可。

## 回执与恢复

回执保存在 `receipts/project_<ID>_voices.json`，包含本地哈希、云端音频 URL、`voiceId`、人物卡 ID 和处理状态，不包含登录凭证。

- `done`：已获得有效 ID；上传阶段自动跳过，绑定阶段仍现场回读人物卡。
- `failed`：平台明确拒绝或本地文件变化；修复原因后可以重试。
- `creating` / `unknown`：请求可能已经写入，但没有拿到可验证结果。工具会先按同名同哈希查“我的音色”；仍查不到就保持阻塞，不盲目重复创建。
- 绑定的 `binding` / `unknown`：先回读人物卡；如果平台已经是目标 `voiceId`，自动确认为完成，否则继续阻塞。

保留整个工具目录和回执。修改清单、音频内容或项目 ID 后，旧回执不会被当作当前批次继续使用。回执损坏也不会静默当成空回执。

## 已知边界

- 文件头检查只能确认 WAV/MP3 基本类型，不代表音频清晰度、声纹授权、时长、采样率或平台验收已经通过。
- 同哈希复用只查操作者账号可见的自定义音色，并要求平台返回可读取的剧梦资源 URL。
- 项目权限、令牌有效性和平台接口变化仍需在接收者账号环境验证。
- 本工具不会为“众人”等群体代称自动选择人物卡，也不会从角色名猜 assetId。

遇到 `code=10` / HTTP 401：令牌失效，重新用自己的账号登录后再运行。HTTP 403：核对该账号是否有目标项目的人物素材写权限。网络或 TLS 错误不要用关闭证书校验绕过。

## 离线验证

```powershell
py -3 -B -m unittest discover -s tests -v
```

实现沿用已验证的接口：`audioAssets` 临时上传、七牛 multipart、`voiceTone/createMine`、`projectLibraryList`、`updateProjectLibrary`，并增加同哈希复用、分阶段确认、精确卡名校验、冲突阻塞、写后回读和断点保护。

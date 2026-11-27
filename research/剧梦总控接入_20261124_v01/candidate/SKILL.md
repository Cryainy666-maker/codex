---
name: dreama
description: 用户总控工作流的剧梦宿主适配入口。查询、保存、资产、配音、代填及生成走当前内置 dreama-cli；不使用独立 Dreama 程序、旧命令表或独立凭据。
metadata:
  upstream_version: "1.0.4"
  host_adapter_version: "1.0.0"
---

# 用户工作流的剧梦入口

本入口只替换平台运输和认证，不替代用户的 AI短剧制作总控、专业技能、已确认格式、认领、预算、引用、原生保存回读或验收。总控正式入口为同工作区 `.agents/skills/drama-novel-video-controller/SKILL.md`；先按总控及 setup 的当前规则和项目事实确定实际任务与授权。

本宿主中执行平台任务时加载 `orix.dreama/dreama-cli`，独立无项目图片加载 `orix.dreama/imagegen`。当前列表没有该技能时报告依赖缺失，不猜调用名或回退独立安装版。仅写提示词用当前 Agent 创作，保存与生成分别沿真实授权；不默认调用平台优化服务。

Dreama 是当前宿主管理入口的占位符，不是 PATH 程序。PowerShell 使用当前调用提供的变量形式：

```powershell
& ([scriptblock]::Create(${env:ORIX_CLI_EXTENSION_DREAMA_DREAMA})) -- <本次已读内置配方的参数>
```

不读取、输出或持久化该变量的值；不搜索同名程序、不裸跑内部程序、不迁凭据、不登录独立 CLI、不切环境或账号。账号沿用客户端；认证失败按内置技能说明处理。普通执行不例行查询账号或全项目，参数以当前内置配方为准，只有缺少契约时才定向查 schema。

原包的 `dreama/SKILL.md` 和旧命令例子保留用于发行完整性，不是本宿主执行契约。旧 `batch_fill.py` 及 `uploads` 的独立凭据/直接 HTTP 路线在本宿主不执行。需要上传、绑定音色、保存多镜或读回时，由当前内置技能的 file upload、素材/音色、workspace 及查询配方承担；保留原专业采用稿、精确对象/引用、操作顺序、唯一写入者和逐卡验收。没有真实替代操作回执，不能登记原生保存或代填已通过。

只做状态查询不启动等待循环。视频接单后默认报告后台生成并结束本轮，只有用户明确要求才有限等待；图片遵循内置技能共享观察预算。未知提交保留原回执，不重放写入。向普通用户用作品名、集数、镜号和结果说话，不展示内部业务 ID。

安装/工具诊断使用工作区 `.zcode/drama-host/workflow.py`；它调用未改动的原包，并明确区分本地文件、宿主发现、认证和真实媒体结果。详细适配及验收边界见 `.zcode/drama-host/README.md`。

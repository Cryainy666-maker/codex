# 开源参考与实际复用

- Tabler Icons React 3.49.0：实际复用操作、排行与冠饰图标，npm锁定版本。MIT，2020-2026 Paweł Kuna；完整许可见third-party/Tabler-Icons-LICENSE.txt。官方项目：https://github.com/tabler/tabler-icons 。完整Tabler界面框架未引入。
- NewsNow / NewsNext：https://github.com/newsnext/newsnow ，原入口https://github.com/ourongxing/newsnow，MIT（2024 ourongxing）。参考按来源适配、缓存和持久存储的思路，没有复制其源码。
- Tabler UI：https://github.com/tabler/tabler ，MIT（2018-2026 Tabler Authors）。参考表格与状态反馈，没有声称移植整个框架。
- REA技能v42，提交ec67aebed02dbd20fa5c7703fcd183ad0b1c343c，CLI6.4.0：https://github.com/morluto/rea 。只分析公开前端静态样本，不将原网站代码、私有后端或授权材料纳入本项目MIT源码。

Vinext/React/Cloudflare等运行依赖由package-lock固定，许可由各依赖包保留。模板构建支持文件按原始来源使用；本项目MIT仅适用于自写界面和榜单业务代码。public/sources为用户提供的发布方榜单证据，原数据与图片仍归原发布方，不作开源再许可。

旧雷达代码许可为AGPL-3.0-only，本项目只读参考其目录发现与观测流程，未复制其实现；独立代码许可不覆盖旧雷达源码。

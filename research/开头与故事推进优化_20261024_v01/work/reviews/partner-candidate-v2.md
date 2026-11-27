# v1.1.26 候选v2补充复核

冻结清单：`candidate-manifest-v2.json`，本体SHA256=`9e27fb6715514681c87742eff3a531337bcf3d5344b15c8c9869e2f365a25ae6`。独立重算当前42文件与清单完全一致。v1探测与漂移记录保留，没有把两份字节合并成一次通过。

实际复核范围仅v1后变动的workflow关联路径比较与新增回归。`linked_path`将非法关联路径转为明确FILE_INVALID并跳过该比较；主稿锚点、主cast比较、短稿跨node比较均使用此处理。合法文件仍用原samefile碰撞判断，未更改类型接口、正常输出或创作规则。

独立反例：分别令skit或promo的script使用`../outside.json`、`C:/outside.json`和反斜杠路径，合计6例。均返回FAIL/FILE_INVALID，没有回落MALFORMED_PROJECT，也没有将非法路径当可用依据。证据在`partner-candidate-v2-probes.json`。新增包内回归确覆盖“另一启用节点使用越界路径”情况。

P3受影响比较通过本次复核，可恢复其候选代码结论。P1/P2及未变P5判断沿用上一份独立实际检查结果。主审315项全回归运行不计作本审阅者运行；P4实际试稿、Word原生/页面效果和安装同步仍未核，不在本补充的通过范围。

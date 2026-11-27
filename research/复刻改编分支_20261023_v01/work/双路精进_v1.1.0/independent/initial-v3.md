# v3 独立初判（测试前）

本次只复查v2两项结构缺陷及必要合法控制，不扩展泛审，未读取root-v3-initial。

- used_parent/ancestors和dispositions已新增全父事件去向；script_units与consumed_script防prompts阶段静默删除或改配采用unit。
- script新ID以source_event_ids递归追溯analysis，不强迫重用源ID；已接受script处置有真实decision引用。
- 总控script必须交source_map；prompt父绑定不再对缺少的script映射使用空循环。

初步同意实现方向，先复跑两项独立坏例及新ID/合法处置控制，再给放行判断。

# 新r3对象独立初判（尚未阅读主代理结论）

本记录仅对当前新增r3同源稿、角色表、两DOCX及其报告作独立只读复核；不倒填为此前合成测试前的独立初判。尚未读取work/root-initial.md、root-scenario-results.json。之前partner/initial.md仍保持原字节与范围。

结论：r3两Word在声明的同源正文、译文、署名、声源和书签映射层通过；当前正式delivery应保持FAIL。缺实际Word重开和所有页渲染证据，不能把OOXML可编辑结构或文档库解析/编辑说成原生Word通过、逐页通过或剧本交付完成。暂未发现因此需要修改skill的缺陷。

## 本次真实输入与输出

- work/root-project/project.json：60af0e94b94e46dc799dffa4d3919edfd3fcad95b57c4f537cf0b23484bb8b34。
- work/script.json：78a08be61b03df9a6a185f5e6505ec8c3ae1ca418226ca8fae42f16de124ba3c。
- work/cast.json：271dae1efbab1b494d975142b8949f3d20dbc9e0345c41fb6885ceca36433215。
- production-r3.docx：cf81f0f8c96c913fefd8326c6b4513125ac582662eb7ad8b674c32aedc4a573f。
- review-r3.docx：fbf67ebe84920b6346651f8ff86525be530c57c504519017fe66b7e2c8ff9c4c。
- work/pair-final.json：564f47e0267b66730528e176bf95a09917a003f62c7161e3cbc47419a64e2281。

独立解包word/document.xml逐段读取两稿文本、起止书签与ID，实跑check_word_pair无report写入参数的只读CLI，完整输出另写partner/r3-pair-independent.json；fresh报告与当前pair-final.json逐对象完全相同。又实跑当前adaptation_workflow check --stage delivery；输入六对象运行前后SHA完全不变。详细段落与书签、状态及原始命令回包保存partner/r3-object-inspection.json、r3-pair-readonly-cli.json、r3-delivery-cli.json。

有一次检查器调用曾尝试将--report指定为partner绝对路径，被正常拒绝为INPUT_ERROR:PATH退出2；没有创建或覆盖主项目文件。随后改用不带report的只读CLI，将stdout保存在partner，未绕过路径隔离。失败回包保留r3-pair-cli.json。

## 独立正文/映射判断

两稿均20段，2集/2场/12个beat、2名角色。各有DOC_TITLE、META_test、CAST_ines/clara、两场标题与12个完整段落正文书签；起止ID成对，正文顺序与同源数组一致，没有发现丢beat、混署名、错VO或以拆词合词偷过比较。

制作版标题、前言、角色说明、场景及发声全西语；审阅版标题/场景中文，两名角色及全部发声署名准确为中文全名-西语全名，西语句后跟当前同源中文译文。7条VO和5条现场dialogue分别准确映射；未见把dialogue擅标VO或额外未映射正文。

实读文本：挡路及戒指仍佩戴、第二集摘下并放桌、最后收回戒指均有可发声VO，已超出仅凭统计数量看旁白的层次；局改后的“No voy a renunciar...”否定和“不放弃”对应。当前12段可读文本未见结构映射矛盾。

这只支持当前小型合成样例的文本映射，不代表已完成完整故事的自然西语、人物知情、全部关键行动、小说独立分析或收费承接验收；例如第二集由要求拿信直接转为信件证实，仍需创作语义审阅决定是否补交接/公开读取的可听衔接，不据此制造程序缺陷。

## delivery与真实工具证据判断

当前delivery_contract.document_review为空，也没有delivery/final_check登记。独立CLI确实退出1、status=FAIL，错误为FILE_INVALID（document_review缺项目相对真实记录路径）及REVIEW_REQUIRED（缺delivery/final_check）。这与当前缺证据状态一致，拒绝合理。

两份render日志均明确FileNotFoundError: LibreOffice soffice.exe was not found on PATH；日志只支持本次渲染未完成，不支持页数、字形、断页、溢出/截断已看过。本轮未另造native reopen=true或虚构页图，不把日志或CLI绿灯当真人行为证据。

缺原生重开和渲染页时应保留受阻/待验，不应降低word_pair合同或补填通过记录。现有最高约束、SKILL和program-contract均明确程序、语义、重开、页面分层；本次未确认文档/代码不一致或隐藏的新强制项。

本初判冻结后才交换主代理结果。后续讨论另写文件，不改本记录。

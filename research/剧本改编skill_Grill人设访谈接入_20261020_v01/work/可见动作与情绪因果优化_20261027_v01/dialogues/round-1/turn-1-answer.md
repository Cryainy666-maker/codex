我先读取指定候选技能及必要引用，再按其中的同源结构补出这段中西语画面示例。

下面是可放入现有场景 `beats` 的同源示例。声画顺序依据你的转述；“微抬嘴角、笑意停住、嘴唇微张”是本次补充的表演建议。

```json
{
  "beats": [
    {
      "type": "action",
      "es": "Rafael Soto está sentado, sosteniendo la hoja de resultados con una mano. Con la otra se ajusta las gafas sin soltar el papel. Durante este gesto se oye la voz retrospectiva de Inés Valdés; Rafael no habla.",
      "zh": "拉斐尔·索托坐着，一只手拿着检查结果纸，另一只手推正眼镜，检查纸仍握在原来的手中。这一动作期间响起伊内斯·巴尔德斯的回顾旁白，拉斐尔没有说话。"
    },
    {
      "type": "vo",
      "speaker": "ines",
      "es": "Durante siete años, aquella frase se repitió.",
      "zh": "七年来，那句话一再重复。",
      "delivery_es": "Voz retrospectiva de Inés sobre la imagen de Rafael ajustándose las gafas.",
      "delivery_zh": "伊内斯的回顾旁白，覆盖拉斐尔推正眼镜的画面。"
    },
    {
      "type": "action",
      "es": "Terminada la voz en off, Rafael empieza a comunicar el resultado, todavía sentado y con la hoja en la mano. Mientras habla, la imagen pasa a Inés: lo mira con las comisuras apenas levantadas, a la espera de la respuesta. Al oír «negativa», ese leve gesto se detiene. Mientras Rafael completa la frase, los ojos de Inés se abren un poco y sus labios quedan entreabiertos. Permanece mirándolo, sin decir nada; la voz del médico continúa fuera de campo, sin interrupción.",
      "zh": "旁白结束后，拉斐尔开始说检查结果，仍坐着，检查纸仍拿在手中。他说话时，画面切到伊内斯：她望着医生，嘴角微微抬起，等待答案。听到“negativa（阴性）”时，那一点笑意停住。随着拉斐尔把整句说完，她的眼睛略微睁大，嘴唇微张，仍望着他，没有出声；医生的现场声音在画外连续说完。"
    },
    {
      "type": "dialogue",
      "speaker": "doctor",
      "es": "La prueba salió negativa. No estás embarazada.",
      "zh": "检查结果是阴性。你没有怀孕。",
      "delivery_es": "Empieza en cuadro y continúa fuera de campo cuando la imagen pasa a Inés. Dice la frase completa una sola vez, sin interrupción.",
      "delivery_zh": "起句时医生在画内，切到伊内斯后继续在画外说完。整句只说一次，跨切连续。"
    }
  ]
}
```

两条已采用西语句均完整保留。女主的错愕由听见结果触发；切到她后，声音仍属于医生的 `dialogue`，她的反应保持无声。
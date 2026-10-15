import {titleIdentity} from './source-adapters.mjs';
import multiTitles from './multi-titles.mjs';
// Human reference translations, keyed to the actual source identity and original.
const titles={
 '6752885d3d9eb9334300b6ca':['Found A Homeless Billionaire Husband for Christmas','圣诞捡到流浪亿万富翁老公'],
 '67c24a90717e250f170c4ebc':["Move Aside! I'm the Final Boss",'退后！我才是最终大佬'],
 '6858f9ac22406d541c068b15':['Daddy Help! Mommy’s in Prison!','爸爸救命！妈妈被关进监狱了'],
 '68239ae8c85961939e012759':['How to Dump a Hockey Star','如何甩掉冰球明星'],
 '6a469b12d3f5c65f7f095b8a':["You've Been Replaced, First Love",'初恋，你已被取代'],
 '6858f98983761bd35a005ddd':['The Reckoning Takes Flight','复仇起飞'],
 '677db51b4b143c5a8007f0f1':['You Fired A Tech Genius','你开除了一位科技天才'],
 '69d91acc42de055eb105ab81':['Runaway Single Mom, Safe in His Arms','逃跑单亲妈妈，在他怀中找到归宿'],
 '67c01b28b0d6fa52350dea61':["The Senator's Son",'参议员之子'],
 '6a72f122a2ed0db5070b250d':['Abandoned Pawn, Unrivaled Dragon King','弃子归来，无敌龙王'],
 '6858fbb2ba1325d77905c8c6':['Cooking My Way Back to Love','用美食找回爱情'],
 '69fa0a977e9368c0730c1459':['Rejected Luna Is the Alpha Queen','被抛弃的露娜竟是阿尔法女王'],
 '6717819be0fbf65fe20f0e4c':['Summer Situationship','夏日暧昧'],
 '68b929384c72c7c64907f813':['Mistaken as His Mate: The Luna’s Regret','错认伴侣：露娜的悔恨'],
 '68c8fb62a739599c100ed1bf':['When Love Walked Away','当爱离开'],
 '6a792e03ee704ba9f605ffb9':["My Billionaire Boss Won't Let Me Quit",'我的亿万总裁老板不让我辞职'],
 '6825b34d0453c1c8c408726f':['Never Reject A Wolf Princess','别拒绝狼人公主'],
 '688b27fc69789c93710bf84e':['The Genius and the Bad Boy','天才与坏男孩'],
 '67693591880cdb5cef0d563a':['Oops! I’m in Love with My Stepbrother','糟糕！我爱上了继兄'],
 '69411cf6384e5d3fe50c93de':['Waterboy','送水男孩'],
 '6771c32e13a2b724ec0341ca':['Baby Trapped by the Billionaire','被亿万富翁的宝宝牵住'],
 '67b821fdd25ca3629404c514':['The Virgin Camp Counselor','青涩的营地辅导员'],
 '6ab48e7290a90172fe09635f':['Roaming the World Untamed','不羁闯天下'],
 '6abc74dd69f0130bc4048506':["The Billionaire's Sister Strikes Back",'亿万富翁妹妹的反击'],
 '6ab48e78dc6fd7ef4a06596e':["Out of Your League: The Billionaire Wife's Revenge",'你高攀不起：亿万富豪妻子的复仇'],
 '6aac64819e2d618b790f0dd8':['Dream On','继续做梦'],
 '6a73e8221ba18f8dcb0e84b9':['Crowned in Silver Blood','银血加冕'],
 '6aac622e968c52e4da007355':['Bound by Hatred','恨意束缚'],
 '6ab6084357304459cf0cfcc5':['Divorced, I Married the Mafioso','离婚后，我嫁给黑帮大佬'],
 '6aacd2ad5611e2928b0c5c98':['Married Off To The Cursed Alpha Daddy','嫁给被诅咒的阿尔法奶爸'],
 '6aa3b5bdd5aadad2080fbafd':['Dragonblood Alpha','龙血阿尔法'],
 '6ab60ad679098aca75062427':["Fire & Ice: Return of the Alpha Queen's Sister",'冰与火：阿尔法女王妹妹归来'],
 '6aa215a349c5e588de0313b9':['So What? Your Dad Loves me','那又怎样？你爸爱的是我'],
 '6ab00279b22e3e67590f8527':['Swapped Bride: Awakening of the True Princess','换嫁新娘：真公主觉醒'],
 '6aabe2c2ddeda4f8620cf697':['Prep School Pop Star!','贵族学校的流行明星'],
 '6a94dd9bda8c8b6cd704fe18':["You Can't Stop My Super X-Ray Vision",'你挡不住我的超级透视眼'],
 '6a82ad6dc5c23b33ea076aa7':['My Boss Is My Secret Online Dom','我的老板竟是秘密网恋的支配者'],
 '6a880a1758adcf20550a8502':['My Protective Mafia Lover','护着我的黑帮恋人'],
 '6a63772975b2eafae30ae379':["My Sex Robot Has My Enemy's Face",'我的亲密机器人长着仇人的脸']
};
export function referenceTitle(row){
 const scene=sceneTitles[row.id];if(scene&&scene[0]===row.original_title)return {title_zh:scene[1],translation_status:'reference',translation_label:'中文参考译名'};
 const goal=goalTitles[row.id];
 if(goal&&goal.platform===row.platform&&goal.language===row.language&&goal.work_id===row.work_id&&titleIdentity(goal.original_title)===titleIdentity(row.original_title))return {title_zh:goal.title_zh,translation_status:'reference',translation_label:goal.needs_context_review?'中文参考译名（暂译待核对）':'中文参考译名'};
 const alias=multiTitles[row.id];
 if(alias&&alias.language===row.language&&titleIdentity(alias.original_title)===titleIdentity(row.original_title))return {title_zh:alias.title_zh,translation_status:'reference',translation_label:'中文参考译名'};
 const value=titles[row.work_id];
 return value&&row.language==='en'&&titleIdentity(value[0])===titleIdentity(row.original_title)?{title_zh:value[1],translation_status:'reference',translation_label:'中文参考译名'}:{title_zh:null,translation_status:'pending',translation_label:'中文名待核对'};
}
import goalTitles from './goal-titles.mjs';
const sceneTitles={
 'sceneweaver:und:YfbZqjyvguVBDuMnfOSR':['Married to the Ice King','嫁给冰山总裁'],
 'sceneweaver:und:3LpgKsP0Uou5bsFT940f':['Tips of Tomorrow','明日小费'],
 'sceneweaver:und:ZFyq7AMcm8aIagkybgvf':["The Wolf Heir's Secret",'狼族继承人的秘密'],
 'sceneweaver:und:UdqHXWsRkG65mg8ifz0V':['Hunt of Vine and Scale','藤与鳞之猎'],
 'sceneweaver:und:a256TBY0z5KIOtyFpivW':['Vows in the Margins','页边誓言'],
 'sceneweaver:und:XZeZoMQiUKcEiuiq8FSy':['The Throneless Heir','失位继承人'],
 'sceneweaver:und:vbCvMvgM692A0qmQmzUw':['The Uninvited Frame','不请自来的画面']
};

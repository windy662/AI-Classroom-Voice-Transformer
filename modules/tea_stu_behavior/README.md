# Teacher And Student Behavior NLP Analyze Module

## Json 解释

```json
{
  "teacher_behavior": [
    {
      "type": 1,  // 1:全班讲解 | 2:个别指导 
      "start_time": "00:08:23",
      "end_time": "00:08:28"
    }
    ......
  ],
  "teacher_behavior_ratio": {
    "guide": "71.54%", // 全班讲解比例
    "teach": "18.34%", // 个别指导比例
    "inspect": "10.12%" // 课堂巡视比例
  },
  "teacher_emotion_per_minute": [
    // 1积极 | 2中性 | 3消极
    2, // 0-1分钟 
    2, // 1-2分钟
    1, // ...
    ......
  ],
  "student_behavior": [
    {
      "type": 3, // 3: 学生回答
      "start_time": "00:00:05",
      "end_time": "00:00:07"
    }
    ......
  ],
  "student_behavior_ratio": "11.76%", // 学生回答在学生行为中的占比
  "behavior_conclusion": "通过对本节课的教学..." // 板块四，师生行为分析总结
  "emotion_conclusion": "本堂课的课堂氛围整体表现积极..." // 板块八，师生情绪分析总结
}
```

## Example

可以从模块调用：
```python
import json
from tea_stu_behavior import behavior_analyze

with open('./input/result.json', 'r', encoding='utf-8') as file:
    cv_obj = json.load(file)

result = behavior_analyze(api_key="YOUR_DASHSCOPE_API_KEY",
                          class_audio_csv='../res/mmexport1747634869973_fix.csv',
                          cv_obj_json=cv_obj)
```

也可以单独直接引入文件
```python
import tea_stu_behavior.async_behavior as ab
import json
import os
from datetime import datetime

with open('./input/result.json', 'r', encoding='utf-8') as file:
    cv_obj = json.load(file)

result = ab.behavior_analyze(api_key="YOUR_DASHSCOPE_API_KEY",
                          class_audio_csv='../res/mmexport1747634869973_fix.csv',
                          cv_obj_json=cv_obj)
path = './output/'
current_time = datetime.now().strftime("%Y-%H-%M-%S")
if not os.path.exists(path):
    os.mkdir(path)
with open(path + current_time + '.json', 'w', encoding='utf-8') as file:
    file.write(result)
```

## 问题
由于是模拟数据，部分数据的格式细节是假定的

* 输入的json中，数字所代表的时间假定为分钟数
```json
{
  "teacher_behavior": {
    "inspection": 3
  },
  "student_behavior": {
    "activity": 7,
    "display": 8,
    "listen": 30,
    "seatwork": 10
  }
}
```

* xy_scope假定是一个数组的样式

```json
"xy_scope": [
  [ -5.0, 5.0 ],
  [ -4.0, 4.0 ]
]
```

以上问题在源码中通过`TODO`标识了出来

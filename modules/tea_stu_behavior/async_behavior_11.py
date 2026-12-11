import json
import pandas as pd
import time
import re
import os
import asyncio
import numpy as np
from datetime import datetime
from tqdm import tqdm
from openai import AsyncOpenAI
from openai import OpenAI

INIT_START_TIME = datetime.strptime('00:00:00', '%H:%M:%S')


# 辅助函数：安全提取时间
def safe_extract_time(time_str, time_pattern):
    """安全地从字符串中提取时间，处理匹配失败的情况"""
    if not time_str or pd.isna(time_str) or not isinstance(time_str, str):
        return None
    match = re.search(time_pattern, time_str)
    return match.group() if match else None


async def _get_response_with_retry(
        client,
        prompt,
        *,
        semaphore,
        model,
        role,
        start_time: str, end_time: str,
        max_retries=5):
    """
    异步函数：向 OpenAI 发送请求并处理重试逻辑。
    """
    for attempt in range(max_retries):
        async with semaphore:
            try:
                completion = await client.chat.completions.create(
                    model=model,
                    messages=_context + [{'role': 'user', 'content': prompt}],
                    temperature=0.0,
                )
                content = completion.choices[0].message.content

                if content == '0':
                    return None

                if role == '教师' or role == '老师':  # 兼容两种教师角色表述
                    role = _DataUnit.TEACHER_ROLE
                else:
                    role = _DataUnit.STUDENT_ROLE

                return _DataUnit(role, int(content), start_time, end_time)

            except Exception as e:
                if attempt == max_retries - 1:
                    print(f"Failed to get response after {max_retries} retries: {str(e)}")
                    return None
                await asyncio.sleep(2 ** attempt)

    print(f"Failed to get response after {max_retries} retries for prompt '{prompt}'.")
    return None


async def _get_response_with_for_emotion_analyze(
        client,
        words_time,
        prompt,
        *,
        semaphore,
        model,
        max_retries=5):
    """
    异步函数：向 OpenAI 发送请求并处理重试逻辑（情绪分析专用）
    """
    for attempt in range(max_retries):
        async with semaphore:
            try:
                completion = await client.chat.completions.create(
                    model=model,
                    messages=[{'role': 'user', 'content': prompt}],
                    temperature=0.0,
                )
                return [int(words_time), completion.choices[0].message.content]
            except Exception as e:
                if attempt == max_retries - 1:
                    print(f"Failed to get response after {max_retries} retries: {str(e)}")
                    return None
                await asyncio.sleep(2 ** attempt)

    print(f"Failed to get response after {max_retries} retries for prompt '{prompt}'.")
    return None


_prompt = """
用户会给出一个课堂情景下的对话，给出的话语格式为，人物身份：内容
例如：
教师：xxxxxxx
或者
学生：.......

对话有如下几种类型：

1. 全班讲解:
教师面向全班对某个概念、原理或方法进行详细的解释和说明。
例如:
教师：加法交换律指两个加数相加，交换加数的位置，和不变。

注意：以问号 “？” 结尾的疑问句不属于此类。
如：
Q: 我们每周一都会进行升旗仪式，如果把旗杆抽象成一条直线，把地面抽象成一个平面，这两者之间是什么位置关系呢？
A: 0

2. 个别指导:
教师面向学生个体有针对性地发起对话，以激发个人潜能、解决个人诉求或深度动态互动。
例如:
教师：XXX，你来说一下什么是一元一次方程？

3. 学生回答：
学生群体或个人对一个问题进行回答
例如：
教师：第一题的答案是什么？
学生：是25
教师：你是如何想到的？
学生：我之前做过类似的题目，通过这样做辅助线就可以解决了

请你判断用户给出的话语是否属于这三种中的一种，全班讲解，答: 1，个别指导，答:2, 学生回答，答:3
若判断不是这三种对话类型中的一种，回答：0
例如：
Q: 教师：加法交换律指两个加数相加，交换加数的位置，和不变。
A: 1

Q: 教师：XXX，你来说一下什么是一元一次方程？
A: 2

Q: 老师：你是如何想到的？
A: 0
Q: 学生：我之前做过类似的题目，通过这样做辅助线就可以解决了
A: 3

如上例：只回复当前用户发送的语句的数字！

注意：以问号 “？” 结尾，疑问句不属于全班讲解。

这段对话理解回复Ok
"""


class _DataUnit:
    TEACHER_ROLE = 0
    STUDENT_ROLE = 1

    def __init__(self, role, words_type, start_time, end_time):
        self.role = role
        self.data = {
            "type": words_type,
            "start_time": start_time,
            "end_time": end_time,
        }


_context = [
    {'role': 'user', 'content': _prompt},
    {'role': 'assistant', 'content': "Ok"}
]

_teacher_list = []
_student_list = []
_emotion_list = []


async def _run(client, data, semaphore_num: int):
    """主函数：异步处理多个任务"""
    semaphore = asyncio.Semaphore(semaphore_num)

    # 调整时间正则表达式，支持 分:秒 格式（如00:04）和 时:分:秒 格式
    time_pattern = re.compile(r'(\d+:\d+(:\d+)?)')

    def extract_time(time_str):
        """提取时间并补全为 时:分:秒 格式"""
        extracted = safe_extract_time(time_str, time_pattern)
        if not extracted:
            return "00:00:00"  # 默认时间

        # 补全为 时:分:秒 格式（如果是分:秒）
        if len(extracted.split(':')) == 2:
            return f"00:{extracted}"
        return extracted

    # 处理下一时间列
    data['next_time'] = data['时间'].apply(extract_time).shift(-1)

    def handle_none(x, replace):
        return x if x is not None and x != 'NaT' else replace

    pbar = tqdm(total=len(data), desc="Processing")

    # 创建异步任务列表
    tasks = [
        _get_response_with_retry(
            client,
            str(f"Q: {row['角色']}：{row['内容']}\nA:"),
            semaphore=semaphore,
            model="deepseek-v3",
            role=row['角色'],
            start_time=extract_time(row['时间']),
            end_time=handle_none(row['next_time'], extract_time(row['时间'])),
        )
        for index, row in data.iterrows()
    ]

    start_time = time.time()

    for future in asyncio.as_completed(tasks):
        try:
            _result = await future
            if _result is not None:
                if _result.role == _DataUnit.TEACHER_ROLE:
                    _teacher_list.append(_result.data)
                else:
                    _student_list.append(_result.data)

            pbar.update(1)
        except Exception as e:
            print(f"Error occurred while processing: {e}")
            continue

    pbar.close()
    end_time = time.time()
    print(f"Elapsed time: {end_time - start_time:.2f} seconds")


def _trans_time(timestamp: datetime):
    """将datetime转换为总秒数"""
    return (timestamp.hour * 3600) + (timestamp.minute * 60) + timestamp.second


def _teacher_behavior_ratio(_other_behavior_time) -> dict:
    to_all_time = INIT_START_TIME
    to_single_time = INIT_START_TIME

    for _data in _teacher_list:
        # 确保时间格式正确解析
        try:
            _st = datetime.strptime(_data['start_time'], '%H:%M:%S')
            _et = datetime.strptime(_data['end_time'], '%H:%M:%S')
        except ValueError:
            continue  # 跳过格式错误的时间数据

        if _data['type'] == 1:
            to_all_time += _et - _st
        elif _data['type'] == 2:
            to_single_time += _et - _st

    to_all_time = _trans_time(to_all_time)
    to_single_time = _trans_time(to_single_time)

    # 计算总时间（转换为秒）
    _other_time = _other_behavior_time + to_all_time + to_single_time
    if _other_time == 0:
        return {'guide': "0.00%", 'teach': "0.00%", 'inspect': "0.00%"}

    return {
        'ratio': {
            'guide': "{:.2%}".format(round(to_all_time / _other_time, 4)),
            'teach': "{:.2%}".format(round(to_single_time / _other_time, 4)),
            'inspect': "{:.2%}".format(round(_other_behavior_time / _other_time, 4))
        },
        'frequency': {
            'guide': to_all_time,
            'teach': to_single_time,
            'inspect': _other_behavior_time,
        }
    }


def _student_behavior_ratio(activity, listen, display, seatwork) -> dict:
    """NLP任务： 学生回答的比例"""
    _student_time = INIT_START_TIME

    for _data in _student_list:
        try:
            _st = datetime.strptime(_data['start_time'], '%H:%M:%S')
            _et = datetime.strptime(_data['end_time'], '%H:%M:%S')
        except ValueError:
            continue

        if _data['type'] == 3:
            _student_time += _et - _st

    reply_time = _trans_time(_student_time)
    all_time = activity + listen + display + seatwork + reply_time

    if all_time == 0:
        return {
            "reply": "0.0%",
            "activity": "0.0%",
            "listen": "0.0%",
            "display": "0.0%",
            "seatwork": "0.0%"
        }

    return {
        'ratio': {
            "reply": "{:.2%}".format(round(reply_time / all_time, 4)),
            "activity": "{:.2%}".format(round(activity / all_time, 4)),
            "listen": "{:.2%}".format(round(listen / all_time, 4)),
            "display": "{:.2%}".format(round(display / all_time, 4)),
            "seatwork": "{:.2%}".format(round(seatwork / all_time, 4))
         },
        'frequency': {
            'reply': reply_time,
            'activity': int(activity),
            'listen': int(listen),
            'display': int(display),
            'seatwork': int(seatwork)
        }
    }


class _AiDialogue:
    def __init__(self, *, api_key: str, model: str, temperature: int):
        self._model = model
        self._temperature = temperature
        self._context = []

        try:
            self._client = OpenAI(
                api_key=api_key,
                base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            )
        except Exception as _e:
            print(f"错误信息：{_e}")
            print("请参考文档：https://help.aliyun.com/zh/model-studio/developer-reference/error-code")

    def get_response_context(self, prompt: str):
        try:
            self._context.append({'role': 'user', 'content': prompt})
            response = self._client.chat.completions.create(
                model=self._model,
                messages=self._context,
                temperature=self._temperature
            )
            self._context.append({'role': 'assistant', 'content': response.choices[0].message.content})
            return response.choices[0].message.content
        except Exception as _e:
            print(f"错误信息：{_e}")
            print("请参考文档：https://help.aliyun.com/zh/model-studio/developer-reference/error-code")

    def get_response(self, prompt):
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[{'role': 'user', 'content': prompt}],
                temperature=self._temperature
            )
            return response.choices[0].message.content
        except Exception as _e:
            print(f"错误信息：{_e}")
            print("请参考文档：https://help.aliyun.com/zh/model-studio/developer-reference/error-code")


async def _emotion_analyze(client, data):
    semaphore = asyncio.Semaphore(40)

    # 调整时间处理，支持分:秒格式
    def _time_to_minutes(time_str: str) -> str:
        # 补全为 时:分:秒 格式
        if len(time_str.split(':')) == 2:
            time_str = f"00:{time_str}"
        try:
            time_obj = datetime.strptime(time_str, '%H:%M:%S')
            return str(time_obj.hour * 60 + time_obj.minute)
        except ValueError:
            return "0"  # 时间格式错误时返回0

    time_pattern = re.compile(r'(\d+:\d+(:\d+)?)')
    data['minutes'] = data['时间'].astype(str).apply(
        lambda s: _time_to_minutes(safe_extract_time(s, time_pattern) or "00:00")
    )

    words_per_minute = data.loc[data['角色'].isin(['教师', '老师'])].groupby('minutes')['内容'].sum().to_dict()

    emotion_prompt = f"""
    对给出的语音片段判断该片段的情感分类，回答一个数字，积极的回复1, 中性的回复2,消极的回复3
    例如：
    回答正确！ 
    1

    两点直接直线最短。 
    2 

    这怎么能回答错误呢？
    3

    注意，只回复数字，不要带有解释性说明或者其他内容，回复的内容仅仅是 1,2,3

    下面是一个语音片段：
    """

    tasks = [
        _get_response_with_for_emotion_analyze(
            client,
            key,
            emotion_prompt + words,
            semaphore=semaphore,
            model='deepseek-v3'
        )
        for key, words in words_per_minute.items()
    ]
    temp_list = []
    for future in asyncio.as_completed(tasks):
        try:
            _result = await future
            if _result:  # 确保结果不为空
                temp_list.append(_result)
        except Exception as e:
            print(f"Error occurred while processing emotion: {e}")
            continue

    # 排序并处理可能的空值
    temp_list.sort(key=lambda x: x[0] if x and len(x) > 0 else 0)
    _emotion_list.extend([item[1] for item in temp_list if item and len(item) > 1])


def _gen_behavior_csv(cv, *, target_dir='./'):
    to_all_time = INIT_START_TIME
    to_single_time = INIT_START_TIME

    for _data in _teacher_list:
        # 确保时间格式正确解析
        try:
            _st = datetime.strptime(_data['start_time'], '%H:%M:%S')
            _et = datetime.strptime(_data['end_time'], '%H:%M:%S')
        except ValueError:
            continue  # 跳过格式错误的时间数据

        if _data['type'] == 1:
            to_all_time += _et - _st
        elif _data['type'] == 2:
            to_single_time += _et - _st

    def _get_percent_str(child, parent) -> str:
        return "{:.0%}".format(round(child / parent, 4))

    # teacher part
    type_one_frequency = _trans_time(to_all_time)
    type_two_frequency = _trans_time(to_single_time)

    inspect_frequency = cv.tea_inspect_time
    teacher_total = type_one_frequency + type_two_frequency + inspect_frequency

    _student_time = INIT_START_TIME
    for _data in _student_list:
        try:
            _st = datetime.strptime(_data['start_time'], '%H:%M:%S')
            _et = datetime.strptime(_data['end_time'], '%H:%M:%S')
        except ValueError:
            continue

        if _data['type'] == 3:
            _student_time += _et - _st

    # student part
    reply_frequency = _trans_time(_student_time)
    activity_frequency = cv.stu_activity
    display_frequency = cv.stu_display
    listen_frequency = cv.stu_listen
    seatwork_frequency = cv.stu_seatwork

    student_total = reply_frequency + activity_frequency + display_frequency + listen_frequency + seatwork_frequency

    data = [
        ['师生行为', '教师行为', '全班讲解', type_one_frequency, teacher_total,
         _get_percent_str(type_one_frequency, teacher_total), '', '49%'],
        ['', '', '个别指导', type_two_frequency, teacher_total, _get_percent_str(type_two_frequency, teacher_total), '',
         '28%'],
        ['', '', '教师巡视', inspect_frequency, teacher_total, _get_percent_str(inspect_frequency, teacher_total), '',
         '30%'],

        ['师生行为', '学生行为', '学生听讲', listen_frequency, student_total,
         _get_percent_str(listen_frequency, student_total), '', '30%'],
        ['', '', '学生回答', reply_frequency, student_total, _get_percent_str(reply_frequency, student_total), '',
         '36%'],
        ['', '', '学生做题', seatwork_frequency, student_total, _get_percent_str(seatwork_frequency, student_total), '',
         '15%'],
        ['', '', '小组活动', activity_frequency, student_total, _get_percent_str(activity_frequency, student_total), '',
         '33%'],
        ['', '', '汇报展示', display_frequency, student_total, _get_percent_str(display_frequency, student_total), '',
         '14%']
    ]

    # 定义列名
    columns = ['维度', '一级指标', '二级指标', '频次（秒）', '总计（秒）', '占比', '汇总', '优质课']

    # 创建DataFrame
    df = pd.DataFrame(data, columns=columns)

    # 保存为CSV文件
    df.to_csv(target_dir + '师生行为.csv', index=False, encoding='utf-8-sig')
    return target_dir + '师生行为.csv'


def _gen_emotion_csv(student_emotions_list, *, target_dir='./'):
    def _get_percent_str(child, parent) -> str:
        return "{:.0%}".format(round(child / parent, 4))

    tea_positive = 0
    tea_neutral = 0
    tea_negative = 0

    for _data in _teacher_list:
        if _data['type'] == 1:
            tea_positive += 1
        elif _data['type'] == 2:
            tea_neutral += 2
        else:
            tea_negative += 3

    tea_total = tea_positive + tea_neutral + tea_negative

    stu_positive = 0
    stu_neutral = 0
    stu_negative = 0
    for x in student_emotions_list:
        stu_positive += x[0]
        stu_neutral += x[1]
        stu_negative += x[2]

    stu_total = stu_positive + stu_neutral + stu_negative

    # 创建数据
    data = [
        ['师生情绪', '教师情绪', '积极', tea_positive, tea_total, _get_percent_str(tea_positive, tea_total), '', '85%'],
        ['', '', '中性', tea_neutral, tea_total, _get_percent_str(tea_neutral, tea_total), '', '10%'],
        ['', '', '消极', tea_negative, tea_total, _get_percent_str(tea_negative, tea_total), '', '5%'],
        ['师生情绪', '学生情绪', '积极', stu_positive, stu_total, _get_percent_str(stu_positive, stu_total), '', '85%'],
        ['', '', '中性', stu_neutral, stu_total, _get_percent_str(stu_neutral, stu_total), '', '15%'],
        ['', '', '消极', stu_negative, stu_total, _get_percent_str(stu_negative, stu_total), '', '5%']
    ]

    # 定义列名
    columns = ['维度', '一级指标', '二级指标', '频次（次）', '总计（次）', '占比', '汇总', '优质课']

    # 创建DataFrame
    df = pd.DataFrame(data, columns=columns)

    # 保存为CSV文件
    df.to_csv(target_dir + '师生情绪.csv', index=False, encoding='utf-8-sig')
    return target_dir + '师生情绪.csv'

class _CvDataRecord:
    def __init__(self, cv):
        self.tea_inspect_time = 0  # type 3 second
        for x in cv['teaActionList']:
            if x['type'] == 3:
                self.tea_inspect_time += x['endTime'] - x['startTime']

        self.stu_display = 0
        self.stu_activity = 0
        self.stu_seatwork = 0
        self.stu_listen = 0
        for x in cv['stuActionList']:
            cur_type = x['type']
            if cur_type == 10:  # 演示汇报
                self.stu_display += x['endTime'] - x['startTime']
            if cur_type == 11:  # 书写
                self.stu_seatwork += x['endTime'] - x['startTime']
            if cur_type == 9:  # 小组讨论
                self.stu_activity += x['endTime'] - x['startTime']
            if cur_type == 12:  # 听讲
                self.stu_listen += x['endTime'] - x['startTime']


def _tran_student_emotions_to_list(cv) -> list:
    stu_emotion_list = []
    for _, value in cv.items():
        stu_emotion_list.append(
            [value[0]['positive'], value[0]['neutral'], value[0]['negative']]
        )
    return stu_emotion_list


def behavior_analyze(*, api_key, class_audio_csv, cv_obj_json):
    # 重置全局列表（避免多次调用时数据残留）
    global _teacher_list, _student_list, _emotion_list
    _teacher_list = []
    _student_list = []
    _emotion_list = []

    _client_async = AsyncOpenAI(
        api_key=api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    )

    try:
        data = pd.read_csv(class_audio_csv, encoding='utf-8')
        # 处理CSV中的角色统一（将"老师"转为"教师"，保持一致性）
        data['角色'] = data['角色'].replace('老师', '教师')
    except Exception as e:
        print(f"读取CSV文件失败: {e}")
        return json.dumps({"error": f"读取CSV文件失败: {str(e)}"}, ensure_ascii=False)

    try:
        asyncio.run(_run(_client_async, data, semaphore_num=40))
    except Exception as e:
        print(f"行为分析处理失败: {e}")
        return json.dumps({"error": f"行为分析处理失败: {str(e)}"}, ensure_ascii=False)

    try:
        _cv_obj = _CvDataRecord(cv_obj_json['data'])

        _student_other_time = _cv_obj.stu_activity + _cv_obj.stu_listen + _cv_obj.stu_display + _cv_obj.stu_seatwork

        is_nice = "合理的"  # TODO: 暂时无法判断

        teacher_behavior_ratio = _teacher_behavior_ratio(int(_cv_obj.tea_inspect_time))
        student_behavior_ratio = _student_behavior_ratio(_cv_obj.stu_activity,
                                                         _cv_obj.stu_listen,
                                                         _cv_obj.stu_display,
                                                         _cv_obj.stu_seatwork)

        conclusion = _AiDialogue(api_key=api_key, model='deepseek-v3', temperature=0)

        behavior_conclusion = conclusion.get_response(f"""
        已经知道：
        1. 优质课的教师全班讲解比例是49%, 本节课的全班讲解比例是：{teacher_behavior_ratio['ratio']['guide']}
        2. 优质课的教师个别指导比例是28%，本节课的个别指导比例是：{teacher_behavior_ratio['ratio']['teach']}
        3. 优质课的教师巡视比例是30%，本节课的教师巡视比例是：{teacher_behavior_ratio['ratio']['inspect']}
        4. 优质课的学生听讲比例是30%，本节课的学生听讲比例是：{"{:.2%}".format(round(int(_cv_obj.stu_listen) / 45, 4))}
        5. 优质课的学生回答比例是36%，本节课的学生回答比例是：{student_behavior_ratio}
        6. 优质课的学生做题比例是15%，本节课的学生做题比例是：{"{:.2%}".format(round(int(_cv_obj.stu_seatwork) / 45, 4))}
        7. 优质课的学生小组活动比例是33%，本节课的比例是：{"{:.2%}".format(round(int(_cv_obj.stu_activity) / 45, 4))}
        8. 优质课的学生汇报展示比例是14%，本节课的比例是：{"{:.2%}".format(round(int(_cv_obj.stu_display) / 45, 4))}
        9. 本节课的教师巡视路线是{is_nice}的。

        请根据上述提供的数据做一个分析总结。总结中不要出现直接的数据，尽量给出正面评价
        - 段落要求： 最多只允许输出内容只有一个换行符，不允许有两个及以上。

        例如：
        教学行为的数据表明，本节课的教学活动设计科学合理，师生互动形式丰富多样。教师在教学过程中，既有效组织了全班的教学活动，又重复关注到个体学生的差异化需求，
        其课堂巡视路线合理，关注范围覆盖全体学生。从学生的表现来看，课堂参与度高，学生通过听讲，回答问题，完成练习，小组合作等多种形式积极参与学习活动，很好的
        体现了以学生为主体的教学理念。建议可以略微减少全班讲解、学生听讲、学生做题等讲授型的教学行为，适当增加个别指导，学生回到，小组活动，汇报展示等有利于促进
        主动学习的行为。
        """)

        asyncio.run(_emotion_analyze(_client_async, data))

        stu_emotions_list = _tran_student_emotions_to_list(cv_obj_json['data']['student_emotions'])
        emotion_conclusion = conclusion.get_response(f"""
        有这样的数组:
        student_emotions: [
            [0, 0, 0], // 第0-1分钟
            [1, 2, 0], // 第1-2分钟
            ......
        ]
        "teacher_emotion_per_minute": [ 2, 1, 2, 1 ...... ],
        
        其中："student_emotions"是包含学生情绪的二维数组，其中外围数组的内容依次表示第几分钟的数据
        student_emotions[0][0] 代表此时高兴等积极情绪的人数
        student_emotions[0][1] 代表此时平静等中性情绪的人数
        student_emotions[0][2] 代表此时有生气，厌恶，害怕，悲伤，惊奇等负面的情绪的人数

        对于"teacher_emotion_per_minute": [ 2, 1, 2, 1 ...... ],
        数组[ 2, 1, 2, 1 ...... ]代表每一分钟的教师的语音片段的情绪，
        1表示积极的，
        2表示中性的
        3代表消极的

        下面给出这样的json字串，请参照上述说明做一个总结，总结中不要出现直接的数据，尽量给出正面评价：
        {json.dumps({"student_emotions": stu_emotions_list})},
        {json.dumps({'teacher_emotion_per_minute': _emotion_list})}
        
        - 段落要求： 最多只允许输出内容只有一个换行符，不允许有两个及以上。
        例如：
        本堂课的课堂氛围良好，教师情绪稳定，有助于.... 学生表现出积极的情绪，有利于....
        """)

        teach_student_behavior = _gen_behavior_csv(_cv_obj)
        teach_student_emotions = _gen_emotion_csv(stu_emotions_list)

        return json.dumps({
            "teacher_behavior": _teacher_list,
            'teacher_behavior_ratio': teacher_behavior_ratio['ratio'],
            'teacher_behavior_frequency': teacher_behavior_ratio['frequency'],
            'teacher_emotion_per_minute': _emotion_list,
            "student_behavior": _student_list,
            'student_behavior_ratio': student_behavior_ratio['ratio'],
            'student_behavior_frequency': student_behavior_ratio['frequency'],
            'behavior_conclusion': behavior_conclusion,
            'emotion_conclusion': emotion_conclusion,
            'teach_student_emotions': teach_student_emotions,
            'teach_student_behavior': teach_student_behavior
        }, ensure_ascii=False)

    except Exception as e:
        print(f"生成结论失败: {e}")
        return json.dumps({"error": f"生成结论失败: {str(e)}"}, ensure_ascii=False)


if __name__ == "__main__":
    try:
        with open(r'D:\pycharm\project_bsd\pythonProject4\CV结果\1.json', 'r', encoding='utf-8') as file:
            cv_obj = json.load(file)

        result = behavior_analyze(
            api_key=os.environ.get("DASHSCOPE_API_KEY", ""),
            # api_key=os.environ.get("DASHSCOPE_API_KEY", ""),
            class_audio_csv=r'D:\pycharm\project_bsd\pythonProject4\csv_results\20250901165429_result.csv',
            cv_obj_json=cv_obj
        )

        result_dict = json.loads(result)
        # 打印解析后的结果（自动格式化）
        print(result_dict)
        print("@#############", type(result_dict))

        path = './output/'
        current_time = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")  # 修正时间格式（原格式有错误）
        if not os.path.exists(path):
            os.makedirs(path)  # 使用makedirs更安全，支持多级目录
        with open(f"{path}{current_time}.json", 'w', encoding='utf-8') as file:
            file.write(result)

    except Exception as e:
        print(f"主程序执行失败: {e}")

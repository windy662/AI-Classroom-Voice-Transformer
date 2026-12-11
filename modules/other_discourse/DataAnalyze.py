import json
import pandas as pd
import re
import jieba.analyse
from datetime import datetime


class _LazyProperty:
    def __init__(self, func):
        self.func = func

    def __get__(self, instance, cls):
        if instance is None:
            return self
        else:
            value = self.func(instance)
            setattr(instance, self.func.__name__, value)
            return value


class DataHandler:
    def __init__(self, path: str, *, encoding: str = 'utf-8'):
        """读取原始CSV文件（不修改内容）"""
        self._dataframe = pd.read_csv(path, encoding=encoding)
        # 保留原始数据，仅在计算时过滤无效值（不修改源数据）
        self._teacher_data = self._dataframe.loc[self._dataframe['角色'] == '老师']  # 匹配CSV中的“老师”
        self._student_data = self._dataframe.loc[self._dataframe['角色'] == '学生']

    @_LazyProperty
    def teacher_words(self) -> str:
        """提取教师非空内容（不修改原始数据）"""
        return ''.join(
            self._teacher_data['内容']
            .astype(str)
            .str.strip()
            .replace('', pd.NA)  # 空字符串视为无效
            .dropna()  # 过滤空值
            .tolist()
        )

    @_LazyProperty
    def student_words(self) -> str:
        """提取学生非空内容（不修改原始数据）"""
        return ''.join(
            self._student_data['内容']
            .astype(str)
            .str.strip()
            .replace('', pd.NA)
            .dropna()
            .tolist()
        )

    def get_speak_speed(self) -> list[int]:
        def _time_to_minutes(time_str: str) -> int:
            """转换MM:SS格式为分钟数（如00:04→0，01:20→1）"""
            try:
                minutes, seconds = map(int, time_str.split(':'))
                return minutes  # 仅取分钟部分
            except (ValueError, IndexError):
                return 0  # 格式错误时返回0

        # 匹配MM:SS格式（兼容CSV中的时间格式）
        time_pattern = re.compile(r'^\d+:\d+$')

        def convert_time(s: str) -> int:
            """安全转换时间，不修改原始数据"""
            s = str(s).strip()  # 处理可能的空值或非字符串
            if time_pattern.match(s):
                return _time_to_minutes(s)
            else:
                # 仅打印警告，不修改原始数据
                print(f"时间格式不匹配（原始值保留）：{s}")
                return 0

        # 复制原始数据进行计算（不修改源数据）
        temp = self._dataframe.copy()

        # 处理时间列（保留原始值，仅在计算时转换）
        temp['minutes'] = temp['时间'].apply(lambda x: convert_time(x))

        # 计算教师发言字数（过滤标点，空内容计为0）
        sign_pattern = re.compile(r'[，,？。. 、；：“”‘’]')
        temp['size'] = temp.apply(
            lambda row:
            len(re.sub(sign_pattern, '', str(row['内容']).strip()))
            if row['角色'] == '老师' and str(row['内容']).strip() else 0,
            axis=1
        )

        # 按分钟分组求和（按时间顺序排列）
        ch_per_minute = temp.groupby('minutes')['size'].sum().sort_index().to_dict()
        return [int(v) for v in ch_per_minute.values()]

    def get_speak_proportion(self) -> str:
        """计算学生发言占比（忽略空内容）"""
        pattern = re.compile(r'[，,？。. 、；：“”‘’]')
        teacher_len = len(re.sub(pattern, '', self.teacher_words))
        student_len = len(re.sub(pattern, '', self.student_words))
        total = teacher_len + student_len

        return "{:.2%}".format(student_len / total) if total != 0 else "0.00%"

    def get_keywords(self):
        """提取教师发言中的关键词"""
        return jieba.analyse.textrank(
            sentence=self.teacher_words,
            topK=10,
            allowPOS=['n', 'nz', 'vd', 'vn', 'ns', 'nr', 'v'],
            withWeight=True,
            withFlag=True,
        )


# if __name__ == '__main__':
#     xx = pd.read_csv('../res/processed_sentences.csv')
#
#     dh = DataHandler('../res/mmexport1747634869973_fix.csv', encoding='utf-8')
#     print(dh.get_speak_speed())
#
#     print(test_data.iloc[:, 1:3].head())
#     import os
#     if not os.path.exists('./kkk'):
#         os.mkdir('./kkk')
#     with open('./kkk/xxx.c', 'w') as file:
#         file.write('#include <stdio.h>')
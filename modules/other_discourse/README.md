# other_discourse

## 返回结果

json格式字符串
* speak_speed: 按顺序，课堂每一分钟的教师发言字数
* proportion: 学生发言在课堂中的占比
* keywords: 课堂关键字 - 频次
* orals: 课堂教师口头用语 - 频次
* forbidden: 违禁词
* conclusion: 结论

## Example

```python
import other_discourse as od

result = od.other_discourse_get('../res/export/mmexport1747634869973_processed.csv',
                               "YOUR_DASHSCOPE_API_KEY")
```

如果想要做有更多其他设置，使用：

```python
import other_discourse as od
ai_llm = od.AiAnalyze('../res/export/mmexport1747634869973_processed.csv',
                      logger_name='context',
                      log_dir_path='xxx/log/',
                      api_key="YOUR_DASHSCOPE_API_KEY",
                      model='deepseek-v3',
                      temperature=0,
                      prompt_path='xxx/config.yaml')

result = ai_llm.get_analyze_result()
```
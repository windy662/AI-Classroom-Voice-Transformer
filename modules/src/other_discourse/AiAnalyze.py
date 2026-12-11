from openai import OpenAI
from functools import wraps
from datetime import datetime
import logging
import json
import yaml
import os

from .DataAnalyze import DataHandler

CURRENT_DIR_PATH = os.path.dirname(os.path.abspath(__file__))


class _AiLogger:
    def __init__(self, logger_name: str, log_dir_path: str):
        self._logger = logging.getLogger(logger_name)
        self._logger.setLevel(level=logging.INFO)

        handler = logging.FileHandler(log_dir_path + logger_name + '_log.txt', mode='w', encoding='utf-8')
        handler.setLevel(logging.INFO)

        formatter = logging.Formatter('%(asctime)s - %(name)s %(levelname)s - %(message)s')
        handler.setFormatter(formatter)

        # console = logging.StreamHandler()
        # console.setLevel(logging.INFO)

        self._logger.addHandler(handler)
        # self._logger.addHandler(console)

    def info(self, message: str):
        self._logger.info(message)

    def debug(self, message: str):
        self._logger.debug(message)

    def warning(self, message: str):
        self._logger.warning(message)

    def error(self, message: str):
        self._logger.error(message)


def _log_context(a_func):
    """带上下文对话日志装饰器"""

    @wraps(a_func)
    def wrapper(self, *args, **kwargs):
        text_input = args[0]
        self.context_logger.info('======User======')
        self.context_logger.info('\n' + text_input)
        _result = a_func(self, *args, **kwargs)
        self.context_logger.info('=======Ai========')
        self.context_logger.info('\n' + _result)
        return _result

    return wrapper


def _save_result_in_file(path):
    def decorator(a_func):
        def wrapper(self, *args, **kwargs):
            current_time = datetime.now().strftime("%Y%m%d%H%M%S")
            result = a_func(self, *args, **kwargs)
            if not os.path.exists(path):
                os.mkdir(path)
            with open(path + '/其他话语分析' + current_time + '.json', 'w', encoding='utf-8') as file:
                file.write(result)
            return result
        return wrapper

    return decorator


class _AiDialogue:
    def __init__(self, *, api_key: str, model: str, temperature: int, logger: _AiLogger):
        self._model = model
        self._temperature = temperature
        self._context = []

        self.context_logger = logger

        try:
            self._client = OpenAI(
                # 若没有配置环境变量，请用阿里云百炼API Key将下行替换为：api_key="sk-xxx",
                api_key=api_key,
                base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            )
        except Exception as _e:
            print(f"错误信息：{_e}")
            print("请参考文档：https://help.aliyun.com/zh/model-studio/developer-reference/error-code")

    def gen_context(self, *args: str):
        args_list = [arg for arg in args]
        pre_config = f'\n'.join(args_list)
        self.get_response_context(f'应该按照如下需求给出回复:\n' + pre_config + '\n这段内容是提出要求，理解回复“Ok”即可')

    @_log_context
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
            self.context_logger.error(f"错误信息：{_e}")
            self.context_logger.error(
                "请参考文档：https://help.aliyun.com/zh/model-studio/developer-reference/error-code")


class AiAnalyze:
    def __init__(self, datafile: str, *,
                 logger_name: str = 'context',
                 log_dir_path: str = CURRENT_DIR_PATH + '/log/',
                 api_key: str = None,
                 model: str = "deepseek-v3",
                 temperature: int = 0,
                 prompt_path: str = CURRENT_DIR_PATH + '/prompt_config/config.yaml'):
        """
        example:
        ai_llm = AiAnalyze("something.csv", api_key = "xxx...xxx")

        :param datafile: 一个csv文件的路径
        :param logger_name: 日志的名称
        :param log_dir_path: 日志文件所在的目录
        :param api_key: api key
        :param model: 模型名称
        :param temperature: 大模型的参数
        :param prompt_path: 做提示词工程，大模型的输出设置
        """
        self._dh = DataHandler(datafile)
        self._llm = _AiDialogue(api_key=api_key,
                                model=model,
                                temperature=temperature,
                                logger=_AiLogger(logger_name, log_dir_path))

        with open(prompt_path, encoding='utf-8') as _file:
            self._prompt_config = yaml.safe_load(_file)

    @_save_result_in_file('./师生话语分析')
    def get_analyze_result(self) -> str:
        """
        :return: 结果字符串，json格式
        """
        _prompt_instruction = self._prompt_config['instruction']
        _prompt_config_format = self._prompt_config['output_format']
        _prompt_outside_data = f'\n'.join([
            self._prompt_config['outside_data'],
            f"\"speak_speed:\" {json.dumps(self._dh.get_speak_speed())}",
            f"\"proportion\": {json.dumps(self._dh.get_speak_proportion())}\n",
        ])
        _prompt_example = self._prompt_config['example']

        self._llm.gen_context(_prompt_instruction,
                              _prompt_config_format,
                              _prompt_outside_data,
                              _prompt_example)

        _result = self._llm.get_response_context(self._dh.teacher_words).strip()
        _result = _result[7:-3] if _result.startswith('```json') else _result

        return _result


def other_discourse_get(path: str, api_key: str) -> str:
    """
    :param path: csv 文件路径
    :param api_key: api_key
    :return: json字符串结果
    """
    ai_llm = AiAnalyze(path, api_key=api_key)

    return ai_llm.get_analyze_result()


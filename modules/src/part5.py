from discourse_form import *
from discourse_function import *
from other_discourse.AiAnalyze import *
import time
import os

T1 = time.time()

API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")
INPUT_FILE = r"D:\pycharm\project_bsd\pythonProject4\csv_results\20251103141106_result.csv"
OUTPUT_DIR = r".\师生话语分析"

time_stamp = datetime.now().strftime("%Y%m%d%H%M%S")

# 话语形式分析
discourse_form = ClassroomDialogueAnalyzer111(
    api_key=API_KEY,
    input_file=INPUT_FILE,
    output_dir=OUTPUT_DIR,
    time_stamp=time_stamp)

discourse_form_results, discourse_form_json = discourse_form.run_analysis()

print("\n话语形式分析结果文件:")
for key, path in discourse_form_results.items():
    print(f"{key}: {path}")
print("\n=== 话语形式分析结果 ===")
print(discourse_form_json)


# 话语功能分析
discourse_function = DiscourseAnalyzer111(
    api_key=API_KEY,
    csv_path=INPUT_FILE,
    output_dir=OUTPUT_DIR,
    time_stamp=time_stamp
    )
discourse_function_results = discourse_function.analyze()
print("\n=== 话语功能分析结果 ===")
print(discourse_function_results["discourse_form"])


# 其他话语分析
other_discourse_result = other_discourse_get(
    api_key=API_KEY,
    path=INPUT_FILE,
    )
print("\n=== 其他话语分析结果 ===")
print(other_discourse_result)

T2 = time.time()
print(f"总用时{T2 - T1}s")

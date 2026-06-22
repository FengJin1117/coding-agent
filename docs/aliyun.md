
# 阿里云百炼拼平台支持的模型列表

- qwen（千问）
- DeepSeek
- 智谱GLM
- MiniMax

# qwen3.7-plus

```python
import os
import dashscope
dashscope.base_http_api_url = "https://llm-ebexw78k6nsrne5g.cn-beijing.maas.aliyuncs.com/api/v1"

messages = [
    {
        "role": "user",
        "content": [
            {"image": "https://help-static-aliyun-doc.aliyuncs.com/file-manage-files/zh-CN/20241022/emyrja/dog_and_girl.jpeg"},
            {"text": "图中描绘的是什么景象?"}]
    }]
response = dashscope.MultiModalConversation.call(
    api_key=os.getenv('DASHSCOPE_API_KEY'),
    model='qwen3.7-plus',
    messages=messages
)
print(response.output.choices[0].message.content[0]["text"])
```

# DeepSeek

- code: deepseek-v4-flash

```python
import os
from dashscope import Generation
import dashscope
dashscope.base_http_api_url = 'https://llm-ebexw78k6nsrne5g.cn-beijing.maas.aliyuncs.com/api/v1'

messages = [
    {"role": "system", "content": "You are a helpful assistant."},
    {"role": "user", "content": "你是谁？"},
]
response = Generation.call(
    # 若没有配置环境变量，请用百炼API Key将下行替换为：api_key = "sk-xxx",
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    model="deepseek-v4-flash",
    messages=messages,
    result_format="message",
    # 开启深度思考
    enable_thinking=True,
)

if response.status_code == 200:
    # 打印思考过程
    print("=" * 20 + "思考过程" + "=" * 20)
    print(response.output.choices[0].message.reasoning_content)
    
    # 打印回复
    print("=" * 20 + "完整回复" + "=" * 20)
    print(response.output.choices[0].message.content)
else:
    print(f"HTTP返回码：{response.status_code}")
    print(f"错误码：{response.code}")
    print(f"错误信息：{response.message}")
```

# 智谱GLM

```python
import os
from dashscope import Generation
import dashscope
dashscope.base_http_api_url = "https://llm-ebexw78k6nsrne5g.cn-beijing.maas.aliyuncs.com/api/v1/"

messages = [{"role": "user", "content": "你是谁？"}]

completion = Generation.call(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    model="glm-5.2",
    messages=messages,
    result_format="message", 
    stream=True,
    incremental_output=True, 
)

is_answering = False

print("=" * 20 + "思考过程" + "=" * 20)

for chunk in completion:
    if (
        chunk.output.choices[0].message.content == ""
        and chunk.output.choices[0].message.reasoning_content == ""
    ):
        pass
    else:
        if (
            chunk.output.choices[0].message.reasoning_content != ""
            and chunk.output.choices[0].message.content == ""
        ):
            print(chunk.output.choices[0].message.reasoning_content, end="", flush=True)
        elif chunk.output.choices[0].message.content != "":
            if not is_answering:
                print("\n" + "=" * 20 + "完整回复" + "=" * 20)
                is_answering = True
            print(chunk.output.choices[0].message.content, end="", flush=True)
```

# MiniMax

- 模型Code: MiniMax/MiniMax-M3

使用样例：
```python
import os
from dashscope import Generation
import dashscope
dashscope.base_http_api_url = "https://llm-ebexw78k6nsrne5g.cn-beijing.maas.aliyuncs.com/api/v1/"

messages = [{"role": "user", "content": "你是谁？"}]

completion = Generation.call(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    model="MiniMax-M2.5",
    messages=messages,
    result_format="message", 
    stream=True,
    incremental_output=True, 
)

is_answering = False

print("=" * 20 + "思考过程" + "=" * 20)

for chunk in completion:
    if (
        chunk.output.choices[0].message.content == ""
        and chunk.output.choices[0].message.reasoning_content == ""
    ):
        pass
    else:
        if (
            chunk.output.choices[0].message.reasoning_content != ""
            and chunk.output.choices[0].message.content == ""
        ):
            print(chunk.output.choices[0].message.reasoning_content, end="", flush=True)
        elif chunk.output.choices[0].message.content != "":
            if not is_answering:
                print("\n" + "=" * 20 + "完整回复" + "=" * 20)
                is_answering = True
            print(chunk.output.choices[0].message.content, end="", flush=True)
```
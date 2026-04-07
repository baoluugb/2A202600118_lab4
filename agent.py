import os
from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage
from tools import search_flights, search_hotels, calculate_budget
from dotenv import load_dotenv

load_dotenv()

# 1. Đọc System Prompt
with open("system_prompt.txt", "r", encoding="utf-8") as f:
    SYSTEM_PROMPT = f.read()

# 2. Khai báo State


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]


# 3. Khởi tạo LLM và Tools
tools_list = [search_flights, search_hotels, calculate_budget]
llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash")
llm_with_tools = llm.bind_tools(tools_list)

# 4. Agent Node


def agent_node(state: AgentState):
    messages = state["messages"]
    if not isinstance(messages[0], SystemMessage):
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + messages

    print("\n" + "="*60)
    print("📨 [AGENT] Đang xử lý...")
    print("="*60)

    response = llm_with_tools.invoke(messages)

    # === LOGGING ===
    if response.tool_calls:
        print(f"\n🔧 [TOOL CALL] LLM gọi {len(response.tool_calls)} tool(s):")
        for i, tc in enumerate(response.tool_calls, 1):
            print(f"\n   Tool #{i}: {tc['name']}")
            print(f"   Arguments: {tc['args']}")
    else:
        print(f"\n💬 [DIRECT ANSWER] LLM trả lời trực tiếp (không gọi tool)")
        print(f"   Content preview: {response.content[:100]}...")

    return {"messages": [response]}


# 5. Custom wrapper cho ToolNode để logging
class LoggingToolNode:
    """Wrapper around ToolNode to add logging"""

    def __init__(self, tools):
        self.tool_node = ToolNode(tools)
        # Create a mapping of tool names to functions
        self.tools_map = {tool.name: tool for tool in tools}

    def __call__(self, state: AgentState):
        messages = state["messages"]
        last_message = messages[-1]

        # Log tool calls before execution
        if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
            print("\n" + "="*60)
            print("⚙️  [TOOL EXECUTION] Đang thực thi tools...")
            print("="*60)

            for tool_call in last_message.tool_calls:
                tool_name = tool_call["name"]
                tool_args = tool_call["args"]
                print(f"\n📍 Executing: {tool_name}")
                print(f"   Input: {tool_args}")

        # Execute tools using the prebuilt ToolNode
        result = self.tool_node.invoke(state)

        # Log outputs
        if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
            result_messages = result.get("messages", [])
            for msg in result_messages:
                if hasattr(msg, 'content'):
                    print(f"\n   Output:\n{msg.content}")
                    print("-" * 60)

        return result


# 6. Xây dựng Graph
builder = StateGraph(AgentState)
builder.add_node("agent", agent_node)

# Use the logging wrapper
logging_tool_node = LoggingToolNode(tools_list)
builder.add_node("tools", logging_tool_node)

# Khai báo edges
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")

graph = builder.compile()

# 7. Chat loop
if __name__ == "__main__":
    # Hiển thị thông tin công cụ available
    print("\n📚 [AVAILABLE TOOLS]")
    print("-" * 60)
    for i, tool in enumerate(tools_list, 1):
        print(f"\n{i}. {tool.name}")
        print(f"   Description: {tool.description.split(chr(10))[0]}")

    print("\n" + "="*60)
    print("💡 Gõ 'quit' hoặc 'exit' để thoát")
    print("="*60)

    conversation_count = 0
    while True:
        user_input = input("\n👤 Bạn: ").strip()
        if user_input.lower() in ("quit", "exit", "q"):
            print("\n👋 Cảm ơn bạn đã sử dụng TravelBuddy. Tạm biệt!")
            break

        if not user_input:
            print("⚠️  Vui lòng nhập câu hỏi.")
            continue

        conversation_count += 1
        print(f"\n{'='*60}")
        print(f"📝 [CONVERSATION #{conversation_count}]")
        print(f"{'='*60}")

        # Invoke graph
        result = graph.invoke({"messages": [("human", user_input)]})
        final = result["messages"][-1]

        print("\n" + "="*60)
        print("✅ [FINAL RESPONSE]")
        print("="*60)
        print(f"\n🤖 TravelBuddy: {final.content}")
        print("\n" + "="*60 + "\n")

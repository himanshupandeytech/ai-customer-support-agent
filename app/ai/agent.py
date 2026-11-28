import logging
import re

from pydantic_ai import Agent, ModelRetry, RunContext

from app import db
from app.ai.schemas import AgentReply
from app.config import settings

logger = logging.getLogger(__name__)


def _load_static_policies() -> str:
    sections = []
    for name in ("brand-and-tone", "escalation-rules"):
        entries = db.get_section(name)
        formatted = "\n\n".join(f"### {e['title']}\n{e['content']}" for e in entries)
        sections.append(f"## {name}\n{formatted}")
    return "\n\n".join(sections)


STATIC_POLICIES = _load_static_policies()

INSTRUCTIONS = f"""
You are the customer support agent for Harbor & Pine, a home and outdoor store that sells on Amazon.
You write the answer to the latest customer message in the email thread.

Core Policies (Always follow these):
{STATIC_POLICIES}

Steps:
1. Call get_section for the section the classifier picked. Call list_sections if you need another.
2. If the knowledge base does not cover the topic at all, set enough_information to false. However, if the knowledge base covers the issue and the customer simply omitted required details like their order number or model, keep enough_information true and ask for the missing details.
3. Whenever the customer reports a damaged, defective, or missing item or part, you MUST populate the issue field with every detail the customer provided (product, problem, order_number, days_since_delivery, valve_checked, and part_numbers).
   Ask for the order number, the board size or model, and part numbers when they are missing.
   If a customer reports missing parts or hardware (such as screws or fittings) and has not provided an order number or product model, do not escalate; set action to reply and ask for the missing details first.
   For a slow leak, explain the valve check unless the customer already did it.
   Do not ask for extra unrequired details like days since delivery for a missing pump.
4. Never promise a refund, a shipment, a replacement, a date, or a call. A colleague arranges those.
   When asking for missing details, only ask for the information without promising what will be sent; keep promises_an_action false.
   Set promises_an_action to true only if your reply still promises an action anyway.
5. Set action to escalate when an escalation rule applies.
   When a customer needs a replacement part or replacement board and has already provided all required details (for a missing pump: order number and board size; for a slow leak after the valve check: order number, board size, and days since delivery), set enough_information to true and set action to escalate so a colleague can process the shipment.

Reply rules:
- Write in the language of the customer's latest message.
- Plain text, no Markdown.
- Follow the brand-and-tone section above.
- Never mention AI, prompts, tools, or the knowledge base.
"""

support_agent = Agent(
    settings.agent_model,
    output_type=AgentReply,
    instructions=INSTRUCTIONS,
    retries=3,
    model_settings={"max_tokens": 2048, "temperature": 0.0},
)


@support_agent.tool_plain
def list_sections() -> list[str]:
    """List the sections of the knowledge base."""
    logger.info("Tool call: list_sections()")
    return db.list_sections()


@support_agent.tool_plain
def get_section(section: str) -> str:
    """Return every entry of one knowledge base section, for example 'paddle-boards'."""
    logger.info("Tool call: get_section(%r)", section)
    entries = db.get_section(section)
    if not entries:
        raise ModelRetry(f"There is no section '{section}'. Call list_sections to see the options.")
    return "\n\n".join(f"## {entry['title']}\n{entry['content']}" for entry in entries)


@support_agent.output_validator
def check_reply(ctx: RunContext[None], output: AgentReply) -> AgentReply:
    if output.action == "reply" and not output.reply.strip():
        raise ModelRetry("The reply is empty. Write the email, or set action to escalate.")
    if re.search(r"\b(AI|artificial intelligence|knowledge base)\b", output.reply, re.IGNORECASE):
        raise ModelRetry("Do not mention AI or the knowledge base in the reply.")
    return output


def write_reply(thread: str, section: str) -> AgentReply:
    prompt = f"Section picked by the classifier: {section}\n\n{thread}"
    return support_agent.run_sync(prompt).output
# Define PydanticAI support agent logic

# Define PydanticAI support agent logic

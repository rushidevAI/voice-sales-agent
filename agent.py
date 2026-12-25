"""LiveKit multi-agent voice sales system (Sales, Technical, Pricing, Escalation).

Run:
    python agent.py console          talk to it in the terminal
    python agent.py dev              connect to LiveKit with auto-reload
    python agent.py start            production
    python agent.py download-files   download VAD/model files (do this at build time)

How the agents share information
  1. Conversation: the new agent receives the full chat history (chat_ctx).
  2. Facts: name, needs, budget and so on are saved in session.userdata (state.py)
     through the save_customer_info tool and written into the next agent's instructions.
"""
import json
import logging
import re
import sys
from datetime import datetime

from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    JobProcess,
    RunContext,
    cli,
    function_tool,
    metrics,
    room_io,
)
from livekit.plugins import cartesia, deepgram, google, silero

import config
import knowledge
import prompts
from state import CustomerState

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("voice-sales-agent")


def build_instructions(
    role: str,
    customer: CustomerState | None = None,
    include_pricing: bool = False,
) -> str:
    """Built fresh on every handoff, so the new agent starts with the latest shared facts."""
    context = knowledge.load_context_text() or "No written company information is available."
    products = knowledge.product_overview_text() or "No product list is available."
    known = (customer or CustomerState()).summary()
    pricing_section = ""
    if include_pricing:
        pricing_section = f"Exact pricing (from products.json):\n{knowledge.pricing_text()}\n\n"
    return (
        f"{role}\n{prompts.VOICE_RULES}\n"
        f"Company information:\n{context}\n\n"
        f"Products (exact prices come from the get_pricing tool):\n{products}\n\n"
        f"{pricing_section}"
        f"What we already know about this customer:\n{known}\n"
        f"{prompts.GROUNDING_RULES}"
    )


# ------------------------------------------------------------------------------
# Agents. Models (STT, LLM, TTS, VAD) live on the session, so a handoff only swaps
# instructions and tools and does not reconnect to any provider.
# ------------------------------------------------------------------------------
class BaseAgent(Agent):
    """Shared tools. Subclasses add their own handoff tools."""

    def __init__(
        self,
        role: str,
        chat_ctx=None,
        customer: CustomerState | None = None,
        include_pricing: bool = False,
    ):
        self.customer = customer if customer is not None else CustomerState()
        super().__init__(
            instructions=build_instructions(role, self.customer, include_pricing=include_pricing),
            chat_ctx=chat_ctx,
        )

    @function_tool
    async def list_products(self, context: RunContext) -> str:
        """List the products the company sells, with a one line description each."""
        return knowledge.list_products_text()

    @function_tool
    async def get_pricing(self, context: RunContext, product_name: str = "") -> str:
        """Get the exact plans and monthly prices. Leave product_name empty for all products.

        Args:
            product_name: Name of the product, for example "Premium Software Suite".
        """
        return knowledge.pricing_text(product_name)

    @function_tool
    async def save_customer_info(
        self,
        context: RunContext,
        name: str = "",
        company: str = "",
        needs: str = "",
        product_interest: str = "",
        budget: str = "",
        team_size: str = "",
        note: str = "",
    ) -> str:
        """Save details the customer shared so every specialist on this call knows them.
        Call this whenever you learn something new. Leave out anything you do not know.

        Args:
            name: The customer's name.
            company: The customer's company.
            needs: What the customer wants to achieve.
            product_interest: The product or plan they are interested in.
            budget: Their budget, in their own words.
            team_size: How many people will use it.
            note: Any other important point to remember.
        """
        return _save_customer_info(
            context.userdata,
            name=name, company=company, needs=needs,
            product_interest=product_interest, budget=budget, team_size=team_size, note=note,
        )


def _save_customer_info(state: CustomerState, **fields) -> str:
    changed = state.update(**fields)
    logger.info("Customer info saved (%s): %s", ", ".join(changed) or "no change", state.summary())
    return "Saved." if changed else "Already saved."


def _safe_filename(name: str) -> str:
    """Make a room name safe to use as a filename on every OS."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name) or "room"


def hand_off(context: RunContext, current: BaseAgent, target_cls, label: str):
    """Switch agent while keeping BOTH the conversation and the saved customer facts.

    Returns only the new agent so on_enter produces a single reply without transfer lag.
    """
    state: CustomerState = context.userdata
    state.handoffs.append(label)
    logger.info("Handoff: %s -> %s", type(current).__name__, target_cls.__name__)
    return target_cls(chat_ctx=current.chat_ctx, customer=state)


class SalesAgent(BaseAgent):
    def __init__(self, chat_ctx=None, customer: CustomerState | None = None):
        super().__init__(role=prompts.SALES_ROLE, chat_ctx=chat_ctx, customer=customer)

    async def on_enter(self):
        logger.info("Active agent: Sales")
        if self.customer.handoffs:  # returning from another specialist
            self.session.generate_reply(instructions=prompts.CONTINUE_REPLY)
        else:
            self.session.generate_reply(instructions=prompts.GREETING_REPLY)

    @function_tool
    async def switch_to_tech_support(self, context: RunContext):
        """Switch to a technical support specialist for technical questions."""
        return hand_off(context, self, TechnicalAgent, "technical")

    @function_tool
    async def switch_to_pricing(self, context: RunContext):
        """Switch to the pricing specialist for detailed pricing questions."""
        return hand_off(context, self, PricingAgent, "pricing")

    @function_tool
    async def switch_to_escalation(self, context: RunContext):
        """Switch to escalation for discounts, refunds, billing, legal, custom enterprise, or human callback requests."""
        return hand_off(context, self, EscalationAgent, "escalation")


class TechnicalAgent(BaseAgent):
    def __init__(self, chat_ctx=None, customer: CustomerState | None = None):
        super().__init__(role=prompts.TECHNICAL_ROLE, chat_ctx=chat_ctx, customer=customer)

    async def on_enter(self):
        logger.info("Active agent: Technical")
        self.session.generate_reply(instructions=prompts.CONTINUE_REPLY)

    @function_tool
    async def switch_to_sales(self, context: RunContext):
        """Switch back to the sales team."""
        return hand_off(context, self, SalesAgent, "sales")

    @function_tool
    async def switch_to_pricing(self, context: RunContext):
        """Switch to the pricing specialist for detailed pricing questions."""
        return hand_off(context, self, PricingAgent, "pricing")

    @function_tool
    async def switch_to_escalation(self, context: RunContext):
        """Switch to escalation for discounts, refunds, billing, legal, custom enterprise, or human callback requests."""
        return hand_off(context, self, EscalationAgent, "escalation")


class PricingAgent(BaseAgent):
    def __init__(self, chat_ctx=None, customer: CustomerState | None = None):
        super().__init__(
            role=prompts.PRICING_ROLE,
            chat_ctx=chat_ctx,
            customer=customer,
            include_pricing=True,
        )

    async def on_enter(self):
        logger.info("Active agent: Pricing")
        self.session.generate_reply(instructions=prompts.CONTINUE_REPLY)

    @function_tool
    async def switch_to_sales(self, context: RunContext):
        """Switch back to the sales team."""
        return hand_off(context, self, SalesAgent, "sales")

    @function_tool
    async def switch_to_tech_support(self, context: RunContext):
        """Switch to a technical support specialist for technical questions."""
        return hand_off(context, self, TechnicalAgent, "technical")

    @function_tool
    async def switch_to_escalation(self, context: RunContext):
        """Switch to escalation for discounts, refunds, billing, legal, custom enterprise, or human callback requests."""
        return hand_off(context, self, EscalationAgent, "escalation")


class EscalationAgent(BaseAgent):
    def __init__(self, chat_ctx=None, customer: CustomerState | None = None):
        super().__init__(role=prompts.ESCALATION_ROLE, chat_ctx=chat_ctx, customer=customer)

    async def on_enter(self):
        logger.info("Active agent: Escalation")
        self.session.generate_reply(instructions=prompts.CONTINUE_REPLY)

    @function_tool
    async def switch_to_sales(self, context: RunContext):
        """Switch back to the sales team."""
        return hand_off(context, self, SalesAgent, "sales")

    @function_tool
    async def switch_to_tech_support(self, context: RunContext):
        """Switch to a technical support specialist for technical questions."""
        return hand_off(context, self, TechnicalAgent, "technical")

    @function_tool
    async def switch_to_pricing(self, context: RunContext):
        """Switch to the pricing specialist for detailed pricing questions."""
        return hand_off(context, self, PricingAgent, "pricing")


# ------------------------------------------------------------------------------
# Session and server
# ------------------------------------------------------------------------------
def build_llm() -> google.LLM:
    kwargs = {"model": config.GEMINI_MODEL, "max_output_tokens": config.GEMINI_MAX_OUTPUT_TOKENS}
    if config.GEMINI_THINKING_LEVEL:
        kwargs["thinking_config"] = {"thinking_level": config.GEMINI_THINKING_LEVEL}
    return google.LLM(**kwargs)


def build_turn_handling() -> dict:
    """Turn handling options tuned from config.py (livekit-agents 1.9.x API)."""
    return {
        "endpointing": {"min_delay": config.ENDPOINTING_MIN_DELAY},
        "preemptive_generation": {"enabled": True, "preemptive_tts": config.PREEMPTIVE_TTS},
    }


def build_session(vad) -> AgentSession[CustomerState]:
    return AgentSession[CustomerState](
        stt=deepgram.STT(model=config.DEEPGRAM_MODEL, language=config.DEEPGRAM_LANGUAGE),
        llm=build_llm(),
        tts=cartesia.TTS(voice=config.CARTESIA_VOICE),
        vad=vad,
        turn_handling=build_turn_handling(),
        userdata=CustomerState(),  # shared by every agent during this call
    )


def noise_cancellation_options():
    """Optional background noise removal (needs LiveKit Cloud and the extra package)."""
    if not config.ENABLE_NOISE_CANCELLATION:
        return None
    try:
        from livekit.plugins import noise_cancellation

        return noise_cancellation.BVC()
    except ImportError:
        logger.warning("ENABLE_NOISE_CANCELLATION=1 but livekit-plugins-noise-cancellation is not installed.")
        return None


server = AgentServer()


def prewarm(proc: JobProcess):
    """Runs once per worker process so the first call has no model-loading delay."""
    proc.userdata["vad"] = silero.VAD.load()


server.setup_fnc = prewarm


@server.rtc_session()
async def entrypoint(ctx: JobContext):
    logger.info("Connecting to room: %s", ctx.room.name)
    ctx.log_context_fields = {"room": ctx.room.name}
    await ctx.connect()

    vad = ctx.proc.userdata.get("vad") or silero.VAD.load()
    session = build_session(vad)

    usage = metrics.UsageCollector()

    @session.on("metrics_collected")
    def _on_metrics(ev):
        metrics.log_metrics(ev.metrics)
        usage.collect(ev.metrics)

    @session.on("error")
    def _on_error(ev):
        logger.error("Session error from %s: %s", ev.source, ev.error)
        if not getattr(ev.error, "recoverable", True):
            try:
                session.say(config.FALLBACK_APOLOGY)
            except Exception:  # if TTS itself is down there is nothing more to do
                logger.exception("Could not speak the fallback apology")

    async def on_shutdown():
        logger.info("Usage summary: %s", usage.get_summary())
        logger.info("Customer details at end of call:\n%s", session.userdata.summary())
        if config.SAVE_TRANSCRIPTS:
            config.TRANSCRIPT_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = config.TRANSCRIPT_DIR / f"{_safe_filename(ctx.room.name)}_{stamp}.json"
            record = {"customer": session.userdata.__dict__, "conversation": session.history.to_dict()}
            path.write_text(json.dumps(record, indent=2, default=str), encoding="utf-8")
            logger.info("Transcript saved to %s", path)

    ctx.add_shutdown_callback(on_shutdown)

    await session.start(
        agent=SalesAgent(customer=session.userdata),
        room=ctx.room,
        room_input_options=room_io.RoomInputOptions(noise_cancellation=noise_cancellation_options()),
    )


if __name__ == "__main__":
    # download-files must work at image build time, before any keys exist.
    if "download-files" not in sys.argv:
        missing = config.missing_env_vars()
        if "console" in sys.argv:  # console mode does not use LiveKit
            missing = [m for m in missing if not m.startswith("LIVEKIT_")]
        if missing:
            sys.exit("Missing environment variables: " + ", ".join(missing) + ". Add them to .env.")
        try:
            knowledge.check_knowledge_ready()
        except knowledge.KnowledgeError as exc:
            sys.exit(f"Startup check failed: {exc}")
        for line in knowledge.context_report():
            logger.info("context/ %s", line)
        logger.info("Startup checks passed (AGENT_ENV=%s).", config.AGENT_ENV)
    cli.run_app(server)

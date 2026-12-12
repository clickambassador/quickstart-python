"""Tool calling: hand the Click Ambassador operations to a model as tools and let it work a task.

No notebook, no framework: the SDK turns operations into tool definitions, the model picks, this file runs the calls.

python tool_calling.py --list                                    the tools the model would get (needs nothing)
python tool_calling.py "Which clipping campaigns pay best?"       a creator token in CLICKAMBASSADOR_API_KEY
python tool_calling.py --audience business "Summarise my active campaigns and their spend"
python tool_calling.py --write "Apply to the best fitness campaign for me"

Needs `pip install -e ".[agent]"` and Anthropic credentials (ANTHROPIC_API_KEY) to talk to the model.

Safety: by default the model gets read-only tools. --write adds the operations that change things. Operations that
move money or delete are never offered, whatever the flags.
"""

from __future__ import annotations

import argparse
import json
from typing import Any, Literal

from clickambassador import APIError, ClickAmbassador, tools

MODEL = "claude-opus-5-5"
SYSTEM = (
    "You work on Click Ambassador, a marketplace where businesses run clipping and ambassador campaigns and creators "
    "join, publish and get paid, through the tools given. Call me_get first to see whom you act as. Money is integer "
    "cents. Where a tool takes dry_run, call it with dry_run true first and report what it answered before the real "
    "call. Finish with a short answer that states what you read and what, if anything, you changed."
)

Audience = Literal["business", "creator"]


def build_tools(audience: Audience, write: bool = False) -> list[dict[str, Any]]:
    """The operations of one side as Anthropic tool definitions. Never anything that moves money or deletes."""
    return [
        dict(tool)
        for tool in tools.anthropic_tools(
            audience=audience, read_only=not write, allow_money_movement=False, allow_destructive=False
        )
    ]


def run_tool(client: ClickAmbassador, allowed: set[str], name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
    """Runs one tool call. Returns the JSON answer and whether it is an error the model should read."""
    if name not in allowed:  # the model can only be trusted to call what it was offered
        return json.dumps({"error": {"code": "forbidden", "message": f"{name} is not offered in this run"}}), True
    try:
        return json.dumps(tools.call_tool(client, name, arguments)), False
    except APIError as error:
        return json.dumps({"error": {"code": error.code, "message": error.message}}), True
    except (TypeError, ValueError, KeyError) as error:  # arguments that do not fit the operation
        return json.dumps({"error": {"code": "invalid", "message": str(error)}}), True


def run(
    client: ClickAmbassador,
    model_client: Any,
    task: str,
    audience: Audience = "creator",
    write: bool = False,
    model: str = MODEL,
    max_steps: int = 25,
) -> str:
    """The loop: ask the model, run the tools it calls, give the results back, until it answers."""
    definitions = build_tools(audience, write)
    allowed = {tool["name"] for tool in definitions}
    messages: list[dict[str, Any]] = [{"role": "user", "content": task}]
    for _ in range(max_steps):
        response = model_client.beta.messages.create(
            model=model,
            max_tokens=16000,
            system=SYSTEM,
            tools=definitions,
            messages=messages,
            # If the model declines a request on policy grounds, the API retries it on a fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            return "The model declined this request."
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "pause_turn":
            continue
        calls = [block for block in response.content if block.type == "tool_use"]
        if not calls:
            return "".join(block.text for block in response.content if block.type == "text")
        results = []
        for call in calls:
            content, is_error = run_tool(client, allowed, call.name, dict(call.input))
            print(f"  {'x' if is_error else '>'} {call.name} {json.dumps(call.input)[:100]}")
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": content, "is_error": is_error})
        messages.append({"role": "user", "content": results})  # every result in one message
    return f"Stopped after {max_steps} steps without a final answer."


def main() -> None:
    parser = argparse.ArgumentParser(description="Hand the Click Ambassador operations to a model as tools.")
    parser.add_argument("task", nargs="?", help="what the model should do")
    parser.add_argument("--audience", choices=["business", "creator"], default="creator")
    parser.add_argument("--write", action="store_true", help="also offer the operations that change things")
    parser.add_argument("--list", action="store_true", help="print the tools the model would get, and stop")
    parser.add_argument("--model", default=MODEL)
    args = parser.parse_args()

    if args.list or not args.task:
        definitions = build_tools(args.audience, args.write)
        print(f"{len(definitions)} tools for a {args.audience}{' (with writes)' if args.write else ' (read only)'}:")
        for tool in definitions:
            print(f"  {tool['name']}")
        return

    import anthropic  # only needed to talk to the model

    with ClickAmbassador() as client:
        print(run(client, anthropic.Anthropic(), args.task, args.audience, args.write, args.model))


if __name__ == "__main__":
    main()

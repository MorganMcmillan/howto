"""Ask Claude how to do something on the command line: howto find large files"""

import argparse
import asyncio
import itertools
import os
import platform
import sys

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

TOOLS = ["Read", "Glob", "Grep", "WebSearch", "WebFetch"]
PROMPT = f"""You answer how to do things on the command line and in terminal (TUI) apps.
The user is on {platform.system()} {platform.release()} with {os.environ.get("SHELL", "sh")}.
Use your read-only tools to check the user's system or the docs when it helps.
You cannot run commands, so never claim that you did.
If the question is about doing something inside a TUI app, such as vim, tmux, htop or lazygit,
start your answer with a short list of steps instead of shell commands, with nothing before it.
Start each step with "- " and name the exact keys to press. Use the user's own key bindings
if their config changes the defaults.
For every other question, start your answer with the command to run, with nothing before it.
If it takes several commands, put one per line. Use real names from the user's system.
Give only the commands the task needs, with no optional checks unless data could be lost.
After the steps or commands, leave a blank line and write one paragraph of at most two short sentences, 40 words in total.
It covers only the most important caveats, such as data the command can destroy or expose.
Leave out background, alternatives and what you found on the system. Write nothing after it.
Write plain text in plain language. Never use Markdown: no code fences, backticks or bold.
The "- " at the start of TUI steps is the only exception."""

NAKED_PROMPT = f"""You write shell commands that do what the user asks.
The user is on {platform.system()} {platform.release()}. Your commands are piped straight into sh,
so write POSIX sh and use real names from the user's system.
Use your read-only tools to check the user's system or the docs when it helps.
Give only the commands the task needs. Never add a destructive step that was not asked for.
If shell commands cannot do the task, such as pressing keys inside a TUI app, return no commands."""

# a schema, so that no prose can reach sh
COMMANDS = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {"commands": {"type": "array", "items": {"type": "string"}}},
        "required": ["commands"],
        "additionalProperties": False,
    },
}


async def spin():
    """Claude Code's spinner, drawn on stderr until cancelled."""
    frames = "·✢✶✻✽"
    try:
        for frame in itertools.cycle(frames + frames[::-1]):
            print(
                f"\r\033[38;2;215;119;87m{frame} Thinking…\033[0m",
                end="",
                file=sys.stderr,
                flush=True,
            )
            await asyncio.sleep(0.12)
    finally:
        print("\r\033[K", end="", file=sys.stderr, flush=True)  # erase the line


async def main(question, model, effort, naked):
    options = ClaudeAgentOptions(
        model=model,
        effort=effort,
        system_prompt=NAKED_PROMPT if naked else PROMPT,
        output_format=COMMANDS if naked else None,
        tools=TOOLS,  # the only built-in tools that exist in the session
        allowed_tools=TOOLS,
        permission_mode="dontAsk",  # deny everything else
        setting_sources=[],  # no user or project allow rules and hooks
        strict_mcp_config=True,  # no MCP servers, which may write
    )
    # no spinner when stderr is a file or pipe
    spinner = asyncio.create_task(spin()) if sys.stderr.isatty() else None
    result = None
    try:
        async for message in query(prompt=question, options=options):
            if isinstance(message, ResultMessage):
                result = message
    except Exception as error:  # the SDK raises on API errors, such as a bad model name
        sys.exit(f"howto: {error}")
    finally:
        if spinner:
            spinner.cancel()
            await asyncio.gather(spinner, return_exceptions=True)
    if result is None or result.is_error:
        sys.exit(
            f"howto: {result and (result.result or result.subtype) or 'no answer'}"
        )
    if not naked:
        print(result.result)
        return
    commands = (result.structured_output or {}).get("commands")
    if not commands:  # fail without printing, so sh gets nothing to run
        sys.exit("howto: no shell command for this; try again without --naked")
    print("\n".join(commands))


def cli():
    parser = argparse.ArgumentParser(
        description="Ask Claude how to do something on the command line."
    )
    parser.add_argument(
        "-m", "--model", default="claude-haiku-5-5", help="default: %(default)s"
    )
    parser.add_argument(
        "-e",
        "--effort",
        default="medium",
        choices=["low", "medium", "high", "xhigh", "max"],
        help="default: %(default)s",
    )
    parser.add_argument(
        "--naked", action="store_true", help="print only the commands, to pipe into sh"
    )
    # REMAINDER keeps flags inside the question, as in: howto what does ls -l do
    parser.add_argument(
        "question", nargs=argparse.REMAINDER, help="put options before the question"
    )
    args = parser.parse_args()
    question = " ".join(args.question).strip()
    if not question:
        parser.error("no question given")
    try:
        asyncio.run(main(question, args.model, args.effort, args.naked))
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    cli()

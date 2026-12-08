"""Behavioral tests for the shared transcript interface."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "lib"))
import transcripts


class TranscriptsTests(unittest.TestCase):
    def test_event_iteration_counts_malformed_lines_and_resumes(self):
        claude = {"type": "user", "message": {"content": "Continue with the changes"}}
        codex = {"type": "response_item", "payload": {"type": "message", "role": "assistant"}}
        cursor = {"role": "user", "message": {"content": "Finish the changes"}}
        for platform, event in (("claude", claude), ("codex", codex), ("cursor", cursor)):
            with self.subTest(platform=platform):
                notes = transcripts.TranscriptDiagnostics()
                lines = ["", "not JSON", "[1, 2]", '{"type":"unknown"}', json.dumps(event), json.dumps(event)]
                self.assertEqual(list(transcripts.iter_events(lines, notes)), [(platform, event)] * 2)
                self.assertEqual((notes.lines, notes.parse_errors), (5, 2))

    def test_user_text_excludes_tool_results_and_supports_codex_event_variants(self):
        blocks = [{"type": "text", "text": "Proceed"}, {"type": "tool_result", "content": "private output"}]
        claude = {"type": "user", "message": {"content": blocks}}
        cursor = {"role": "user", "message": {"content": "Proceed"}}
        codex_message = {
            "type": "response_item",
            "payload": {"role": "user", "type": "message", "content": [{"type": "input_text", "text": "Proceed"}]},
        }
        codex_event = {"type": "event_msg", "payload": {"type": "user_message", "message": "Proceed"}}
        for platform, event in (
            ("claude", claude),
            ("cursor", cursor),
            ("codex", codex_message),
            ("codex", codex_event),
        ):
            with self.subTest(platform=platform, event=event.get("type", "message")):
                self.assertEqual(transcripts.user_text(event, platform), ["Proceed"])
        claude["message"]["content"] = [None, *blocks]
        with self.assertRaises(transcripts.TranscriptShapeError):
            transcripts.user_text(claude, "claude")
        self.assertEqual(transcripts.user_text(claude, "claude", strict=False), ["Proceed"])

    def test_strip_host_wrappers_from_user_text(self):
        prompt = "/trackbed:qa Please check the revised page."
        wrapped = (
            "<system-reminder>Earlier context</system-reminder>"
            "<system_instruction>Conductor setup\n</system_instruction>\n"
            "<system_instruction>More setup</system_instruction>"
            '<system-reminder source="host">Background context</system-reminder>'
            + prompt
            + "<task-notification>Background result</task-notification>"
        )
        cases = (
            ("claude", {"type": "user", "message": {"content": wrapped}}),
            ("claude", {"type": "user", "message": {"content": [{"type": "text", "text": wrapped}]}}),
            ("codex", {"type": "event_msg", "payload": {"type": "user_message", "message": wrapped}}),
            (
                "codex",
                {
                    "type": "response_item",
                    "payload": {
                        "type": "message",
                        "role": "user",
                        "content": [{"type": "input_text", "text": wrapped}],
                    },
                },
            ),
        )
        for platform, event in cases:
            with self.subTest(platform=platform, event=event):
                [text] = transcripts.user_text(event, platform)
                self.assertEqual(transcripts.strip_host_wrappers(text).strip(), prompt)

        self.assertEqual(transcripts.strip_host_wrappers(prompt), prompt)
        self.assertEqual(
            transcripts.strip_host_wrappers(
                "<system_instruction>Conductor quotes <system_instruction> here.</system_instruction>" + prompt
            ),
            prompt,
        )
        quoted_prompt = prompt + " Explain `</system_instruction>`."
        self.assertEqual(
            transcripts.strip_host_wrappers(
                "<system_instruction>Conductor quotes `<system_instruction>` here.</system_instruction>" + quoted_prompt
            ),
            quoted_prompt,
        )
        for quoted_code in (
            "Example: `write </system_instruction> on its own line` then finish setup.",
            "Example: ``write <system_instruction> after a ` backtick`` then finish setup.",
        ):
            with self.subTest(quoted_code=quoted_code):
                self.assertEqual(
                    transcripts.strip_host_wrappers(
                        f"<system_instruction>{quoted_code}</system_instruction>{quoted_prompt}"
                    ),
                    quoted_prompt,
                )
        self.assertEqual(
            transcripts.strip_host_wrappers(
                "Keep <system-reminder> literal. <task-notification>Noise</task-notification>"
            ),
            "Keep <system-reminder> literal.  ",
        )

    def test_code_examples_do_not_change_the_conductor_boundary(self):
        prompt = "/trackbed:qa Explain `</system_instruction>`."
        for preamble, separator in (
            ("Use \\` to show a literal backtick.", "\n"),
            ("An unmatched backtick: `", "\n\n"),
            ("Setup\n```xml\n\n</system_instruction>\n\n```\nMore setup", "\n"),
        ):
            with self.subTest(preamble=preamble):
                text = f"<system_instruction>{preamble}</system_instruction>{separator}{prompt}"
                self.assertEqual(transcripts.strip_host_wrappers(text), separator + prompt)

    def test_fences_hide_only_their_own_example_tags(self):
        prompt = "\n/trackbed:qa Check the revised page.\n\n```python\nprint(1)\n```"
        for fence in (
            "```xml\n\n</system_instruction>\n\n```\nSetup",
            "\n```xml\n\n</system_instruction>\n\n```",
            "\n10. Example\n    ```xml\n\n    </system_instruction>\n\n    ```\nSetup",
            "\n```xml\n``` appears here\n</system_instruction>\n````\nSetup",
            "\n~~~xml\n\n</system_instruction>\n\n~~~\nSetup",
        ):
            with self.subTest(fence=fence):
                preamble = f"<system_instruction>{fence}</system_instruction>"
                self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt), prompt)
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([preamble, prompt]), ["", prompt])

        for opener, closer, indent in (
            ("~~~xml", "~~~", ""),
            ("```xml", "````", ""),
            ("10. Example\n    ```xml", "    ```", "    "),
        ):
            with self.subTest(opener=opener):
                example = (
                    f"{prompt}\n\n{opener}\n\n{indent}<system-reminder>Literal sample</system-reminder>\n\n{closer}"
                )
                self.assertEqual(transcripts.strip_host_wrappers(example), example)

    def test_unmatched_host_delimiters_do_not_pair_with_user_examples(self):
        inline_prompt = "\n/trackbed:qa Explain `example`."
        for host_code, prompt, ambiguous_if_cut in (
            ("Use a stray `", inline_prompt, False),
            (r"Use a partially escaped run \``", inline_prompt, False),
            ("Use an unmatched fence:\n```xml", "\n\n/trackbed:qa Explain this.\n\n```\nexample\n```", False),
            (
                "Use an unmatched fence:\n```xml",
                "\n\n/trackbed:qa Explain this.\n\n```xml\n</system_instruction>\n```",
                True,
            ),
        ):
            with self.subTest(host_code=host_code):
                text = f"<system_instruction>{host_code}\n</system_instruction>{prompt}"
                self.assertEqual(transcripts.strip_host_wrappers(text), prompt)
                # An info-string example can also be literal content inside
                # the host fence when the tail of the record is missing.
                expected = "" if ambiguous_if_cut else prompt
                self.assertEqual(transcripts.strip_host_wrappers(text, truncated=True), expected)

        incomplete = "<system_instruction>\n```xml\n</system_instruction>\n```\nStill host context with an `example`"
        self.assertEqual(transcripts.strip_host_wrappers(incomplete, truncated=True), "")

        fenced_prompt = "\n/trackbed:qa Explain this.\n\n```\n</system_instruction>\n```"
        attached = "<system_instruction>\n```xml\nHost sample\n```</system_instruction>"
        self.assertEqual(transcripts.strip_host_wrappers(attached + fenced_prompt), fenced_prompt)

    def test_standalone_conductor_close_distinguishes_inline_examples(self):
        prompt = "\n\n/trackbed:qa Explain this <system_instruction>literal XML</system_instruction>."
        for example in ("Explain </system_instruction> in prose.", "Explain the syntax <system_instruction> in prose."):
            with self.subTest(example=example):
                preamble = f"<system_instruction>{example}\n</system_instruction>"
                self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt), prompt)

    def test_conductor_recovery_preserves_existing_fence_pairs(self):
        marker = "</system_instruction>"
        example = f"```xml\n{marker}\nExample payload\n```"
        prompt = "\n/trackbed:qa Explain `example`."
        for host, expected in (
            (f"Example `line\n{marker}\nliteral end`\nThen setup.\n{marker}", prompt),
            (f"{example}\nA stray `\n{marker}", prompt),
            (f"```xml\n<system_instruction>```\n{marker}\n```\nHost-only\n{marker}", prompt),
            (f"```xml\n```{marker}\nExample payload\n```\nHost-only\n{marker}", prompt),
            (f"{example}\nHost-only\n\n```text\nAnother host example\n```\nStill host context", ""),
        ):
            with self.subTest(host=host):
                text = f"<system_instruction>\n{host}" + expected
                self.assertEqual(transcripts.strip_host_wrappers(text, truncated=True), expected)
                if expected:
                    self.assertEqual(transcripts.strip_host_wrappers(text), expected)

    def test_fences_restart_outside_their_host_or_list_container(self):
        sample = "<system-reminder>Literal sample</system-reminder>"
        fence = f"```xml\n\n{sample}\n\n```"
        ordinary = f"Explain this Markdown.\n\n{fence}"
        user_examples = (
            f"Explain this Markdown.\n\n```xml\n```</system_instruction>\n\n{sample}\n\n```",
            f"10. Example\n    ~~~text\n    First snippet\n\n{ordinary}",
        )
        for prompt in user_examples:
            with self.subTest(prompt=prompt):
                self.assertEqual(transcripts.strip_host_wrappers(prompt), prompt)
                wrapped = "<system_instruction>Host rules</system_instruction>" + prompt
                self.assertEqual(transcripts.strip_host_wrappers(wrapped), prompt)
        unclosed_host = "<system_instruction>\n~~~md\nHost setup\n</system_instruction>\n"
        self.assertEqual(transcripts.strip_host_wrappers(unclosed_host + ordinary), "\n" + ordinary)

    def test_closer_selection_preserves_nested_and_adjacent_prompts(self):
        prompt = "\n\n/trackbed:qa Explain the behavior."
        nested = (
            "<system_instruction>Explain <system_instruction> in prose.\n"
            "<system_instruction>Nested example\n</system_instruction>\n\n"
            "Host sentinel\n</system_instruction>"
        )
        self.assertEqual(transcripts.strip_host_wrappers(nested + prompt), prompt)
        adjacent = "/trackbed:qa Explain this XML tag:\n</system_instruction>\n\nKeep the sample intact."
        self.assertEqual(
            transcripts.strip_host_wrappers("<system_instruction>Workspace setup </system_instruction>" + adjacent),
            adjacent,
        )

    def test_conductor_recognizes_the_boundary_before_the_users_quoted_code(self):
        marker = "</system_instruction>"
        prompt = "\n/trackbed:qa Explain the behavior."
        for host, suffix in (
            (f"Explain {marker}, then finish setup.\n{marker}", prompt),
            (f"Explain \\{marker}. Then finish setup.\n{marker}", prompt),
            (f"Host setup `\n{marker}", f"{prompt} Explain `{marker}`."),
            (f"~~~md\n{marker}", f"{prompt}\n\n~~~\n{marker}\n~~~"),
            (
                f"Explain <system_instruction> in prose.\n{marker}",
                f"{prompt}\n<system_instruction>Typed sample\n{marker}\n\nKeep the sample intact.",
            ),
            (f"> ~~~xml\n> {marker}\n> ~~~\nHost context\n{marker}", prompt),
            (
                f"```xml\nHost sample\n```{marker}",
                f"{prompt}\n\n```text\nA complete user example\n```\n\n    {marker}\nKeep this.",
            ),
        ):
            with self.subTest(host=host):
                preamble = f"<system_instruction>\n{host}"
                self.assertEqual(transcripts.strip_host_wrappers(preamble + suffix), suffix)
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([preamble, suffix]), ["", suffix])

    def test_blockquoted_and_indented_code_keep_literal_reminders(self):
        tag = "<system-reminder>Literal sample</system-reminder>"
        for code in (
            f"> ~~~xml\n> {tag}\n> ~~~",
            f"- > ~~~xml\n  > {tag}\n  > ~~~",
            f"> - ~~~xml\n>   {tag}\n>   ~~~",
            f"```xml\n> ```\n{tag}\n```",
            f"    {tag}",
        ):
            with self.subTest(code=code):
                prompt = f"Explain this example.\n\n{code}"
                self.assertEqual(transcripts.strip_host_wrappers(prompt), prompt)

    def test_recovery_does_not_cross_the_next_preamble(self):
        close = "</system_instruction>"
        prompt = f"\n\n/trackbed:qa Check the revised page.\n\n~~~\n{close}\n~~~"
        leading = f"<system_instruction>\nFirst block\n~~~md\n{close}\n\n<system_instruction>\nSecond block\n{close}"
        self.assertEqual(transcripts.strip_host_wrappers(leading + prompt), prompt)
        self.assertEqual(transcripts.strip_host_wrappers(leading + prompt, truncated=True), prompt)
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([leading, prompt]), ["", prompt])

        second_example = f"<system_instruction>\n~~~xml\n{close}\nSecond host sentinel\n~~~"
        first = f"<system_instruction>\n~~~xml\n{close}\n\n"
        self.assertEqual(transcripts.strip_host_wrappers(first + second_example, truncated=True), "")
        self.assertEqual(transcripts.strip_host_wrappers(first + second_example + f"\n{close}" + prompt), prompt)

    def test_recovery_keeps_fences_in_their_own_container(self):
        close = "</system_instruction>"
        host_examples = (
            f"~~~xml\n{close}\nHost example\n~~~\n\n- ~~~\n  Host context\n  ~~~",
            f"```xml\n{close}\n\n``` literal `tick`\n\n```",
            f"~~~xml\n{close}\nHost example\n~~~\n\nAnother host example\n\n~~~\nSecond example\n~~~",
            f"- ~~~xml\n  {close}\n  Host sentinel\n  ~~~\n\n~~~\nSecond host example\n~~~",
        )
        for host in host_examples:
            with self.subTest(host=host):
                incomplete = f"<system_instruction>\n{host}"
                self.assertEqual(transcripts.strip_host_wrappers(incomplete, truncated=True), "")
                prompt = "\n\n/trackbed:qa Check the revised page."
                self.assertEqual(transcripts.strip_host_wrappers(f"{incomplete}\n{close}{prompt}"), prompt)

    def test_recovery_pairs_consecutive_fences_from_the_prompt_boundary(self):
        close = "</system_instruction>"
        user = "\n\nReview the release notes.\n\n"
        examples = "".join(f"~~~\nExample {i}.\n~~~\n\n" for i in range(3)).rstrip()
        preamble = f"<system_instruction>\nHost context.\n~~~md\n{close}"
        prompt = user + examples
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([preamble, prompt]), ["", prompt])
        self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt, truncated=True), prompt)
        quoted_prompt = user + f"~~~\n{close}\n\nExample.\n~~~\n\n" + examples
        self.assertEqual(transcripts.strip_host_wrappers(preamble + quoted_prompt), quoted_prompt)

        host = f"<system_instruction>\n~~~md\n{close}\n\nHost example.\n~~~\n\n{examples}"
        self.assertEqual(transcripts.strip_host_wrappers(host, truncated=True), "")
        self.assertEqual(transcripts.strip_host_wrappers(f"{host}\n{close}{user}"), user)

    def test_recovery_from_crlf_and_literal_attachments_preserves_host_depth(self):
        close = "</system_instruction>"
        prompt = "\n\nReview the release notes."
        crlf = f"<system_instruction>\n~~~xml\n{close}\n\nHost context.\n\n~~~text\nNested sample\n~~~"
        nested = "<system_instruction>\n<system_instruction>\n~~~text\n"
        nested += f"~~~{close}\nHost example\n" * 3 + f"~~~\n{close}"
        for body, newline in ((crlf, "\r\n"), (nested, "\n")):
            with self.subTest(newline=newline):
                self.assertEqual(transcripts.strip_host_wrappers(body.replace("\n", newline), truncated=True), "")
                text = f"{body}\n{close}{prompt}".replace("\n", newline)
                self.assertEqual(transcripts.strip_host_wrappers(text), prompt.replace("\n", newline))
        command_example = crlf.replace("Host context.", "/trackbed:qa Host example.")
        self.assertEqual(transcripts.strip_host_wrappers(f"{command_example}\n{close}{prompt}"), prompt)

    def test_recovery_reaches_the_end_of_an_adjacent_nested_preamble(self):
        close = "</system_instruction>"
        prompt = "\n\n/trackbed:qa Review the release notes."
        first = f"<system_instruction>\n~~~md\n{close}\n\n"
        fence = "~~~xml\nHost example\n~~~\n"
        nested = "<system_instruction>\nNested context\n"
        for body in (fence + nested, nested + fence):
            with self.subTest(body=body):
                second = f"<system_instruction>\n{body}{close}"
                self.assertEqual(transcripts.strip_host_wrappers(first + second, truncated=True), "")
                preamble = f"{first}{second}\n{close}"
                self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt), prompt)
                self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt, truncated=True), prompt)
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([preamble, prompt]), ["", prompt])

    def test_recovery_covers_all_adjacent_wrappers_and_their_complete_fences(self):
        close = "</system_instruction>"
        prompt = "\n\nReview the release notes."
        for bodies in (
            ("~~~md", "Second host frame.", "~~~xml\nThird host example.\n~~~"),
            ("~~~md", f"```xml\n~~~xml\n{close}\nHost example.\n~~~\n```"),
        ):
            with self.subTest(bodies=bodies):
                frames = "\n\n".join(f"<system_instruction>\n{body}\n{close}" for body in bodies)
                self.assertEqual(transcripts.strip_host_wrappers(frames + prompt), prompt)
                self.assertEqual(transcripts.strip_host_wrappers(frames + prompt, truncated=True), prompt)
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([frames, prompt]), ["", prompt])

    def test_adjacent_recovery_preserves_the_boundary_next_to_completed_fences(self):
        close = "</system_instruction>"
        first = f"<system_instruction>\n~~~md\n{close}"
        second = f"<system_instruction>\n~~~md\n{close}\n\nHost-only example.\n~~~\n~~~\n{close}"
        preamble = f"{first}\n\n{second}"
        prompt = "\n\nUser prompt.\n\n~~~\nCode\n~~~"
        self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt), prompt)
        self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt, truncated=True), prompt)
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([preamble, prompt]), ["", prompt])

    def test_adjacent_recovery_scans_a_bounded_amount_of_text(self):
        close = "</system_instruction>"
        first = f"<system_instruction>\n~~~md\n{close}"
        second = f"<system_instruction>\n```xml\n~~~xml\nHost example.\n~~~\n{close}"
        preamble = f"\n\n{first}\n\n{second}" * 256
        prompt = "\n\nUser prompt.\n\n~~~\nCode\n~~~"
        for clean, value, expected in (
            (transcripts.strip_host_wrappers, preamble + prompt, prompt),
            (transcripts.strip_host_wrappers_from_blocks, [preamble, prompt], ["", prompt]),
        ):
            with self.subTest(clean=clean.__name__):
                with patch.object(transcripts, "_fence_spans", wraps=transcripts._fence_spans) as scan:
                    self.assertEqual(clean(value), expected)
                    self.assertLess(sum(len(call.args[0]) for call in scan.call_args_list), 4 * len(preamble))

    def test_recovery_preserves_a_complete_wide_host_fence_and_a_later_user_literal(self):
        close = "</system_instruction>"
        preamble = f"<system_instruction>\n~~~~\nExample\n~~~\n{close}\nHost notes.\n~~~~\n{close}"
        prompt = f"\n\nReview this.\n\n~~~~\nExample\n~~~\n{close}\nMore\n~~~~"
        self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt, truncated=True), prompt)

        preamble = f"<system_instruction>\n~~~md\n{close}"
        prompt = f"\n\nReview the notes.\n\n~~~\nExample\n~~~\n\nThe recorded delimiter is\n{close}\nWhat is it?"
        self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt), prompt)

    def test_nested_host_wrapper_after_a_literal_unpaired_opener(self):
        first = "<system-reminder>Illustrate a bare <system-reminder> opener</system-reminder>\n"
        second = "<system-reminder><system-reminder>Inner context</system-reminder>Outer context</system-reminder>\n"
        prompt = "\n/trackbed:qa Review the release notes."
        wrapped = first + second + "<system_instruction>Workspace setup</system_instruction>" + prompt
        self.assertEqual(transcripts.strip_host_wrappers(wrapped), prompt)

    def test_conductor_framing_supports_crlf_and_same_line_nested_tags(self):
        close = "</system_instruction>"
        prompt = "\r\n\r\n/trackbed:qa Check the revised page.\r\n\r\n~~~text\r\nSample\r\n~~~"
        leading = f"<system_instruction>\r\n~~~xml\r\n{close}"
        self.assertEqual(transcripts.strip_host_wrappers(leading + prompt), prompt)
        self.assertEqual(transcripts.strip_host_wrappers(leading + prompt, truncated=True), "")

        for body in (
            f"Workspace context <system_instruction> nested notes{close}",
            f"Explain {close} /usr/bin is the install location.",
            f"Explain {close} $PATH is used here.",
        ):
            with self.subTest(body=body):
                leading = f"<system_instruction>\r\n{body}\r\nOuter sentinel\r\n{close}"
                self.assertEqual(transcripts.strip_host_wrappers(leading + prompt), prompt)

        compact = f" Please explain the literal XML closing tag:\n{close}\nKeep this."
        self.assertEqual(
            transcripts.strip_host_wrappers(f"<system_instruction>Workspace setup {close}{compact}"), compact
        )

    def test_framed_conductor_close_ignores_quoted_prose_markers(self):
        close = "</system_instruction>"
        opener = "<system_instruction>"
        prompt = "\n\n/trackbed:qa Review the release notes."
        for example in (
            f"> {close}",
            f">{close}",
            f"10. Example\n    > {close}",
            f"- > {close}",
            f"Example closing tag ({close}) shown in prose.",
            rf"Show \`{close}\` in prose.",
            f"The delimiter is **{close}** in this example.",
            f"> {opener}",
            f"10. Example\n    > {opener}",
            f"Example opening tag ({opener}) shown in prose.",
            f"Example opening tag: {opener}",
            f"The delimiter is **{opener}** in this example.",
            f'Show the delimiter "{opener}" in this example.',
            f"Show the delimiter “{opener}” in this example.",
        ):
            with self.subTest(example=example):
                prefix = f"<system_instruction>\n{example}\nHost-only context."
                self.assertEqual(transcripts.strip_host_wrappers(prefix, truncated=True), "")
                preamble = f"{prefix}\n\nMore host context.\n{close}"
                for separator in ("\n", "\n\n"):
                    suffix = separator + prompt.lstrip()
                    self.assertEqual(transcripts.strip_host_wrappers(preamble + suffix), suffix)
                    self.assertEqual(transcripts.strip_host_wrappers_from_blocks([preamble, suffix]), ["", suffix])

    def test_native_frame_close_takes_precedence_over_a_single_newline_example(self):
        preamble = "<system_instruction>\n</system_instruction>\nHost example.\n</system_instruction>"
        prompt = "\n\n/trackbed:qa Review the release notes."
        self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt), prompt)
        self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt, truncated=True), prompt)

    def test_compact_conductor_close_consumes_nested_wrappers_with_padded_payloads(self):
        opener = "<system_instruction>"
        close = "</system_instruction>"
        prompt = "\nReview the notes"
        for nested in (
            f" {opener} nested setup{close} More host context",
            f" {opener} first setup{close} and {opener} second setup{close} More host context",
        ):
            with self.subTest(nested=nested):
                self.assertEqual(
                    transcripts.strip_host_wrappers(f"{opener}Workspace setup{nested}{close}{prompt}"), prompt
                )
        for suffix in (prompt, " Review the notes"):
            self.assertEqual(
                transcripts.strip_host_wrappers(f"{opener}Mention {opener} in setup{close}{suffix}"), suffix
            )

    def test_frame_close_at_a_block_boundary_keeps_the_next_block(self):
        close = "</system_instruction>"
        preamble = f"<system_instruction>\nWorkspace setup.\n{close}"
        for prefix in ("", "/help ", "/trackbed:qa "):
            prompt = f"{prefix}Explain the delimiter.\n{close}\n\nKeep this explanation."
            with self.subTest(prefix=prefix):
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([preamble, prompt]), ["", prompt])
                self.assertEqual(transcripts.strip_host_wrappers([preamble, prompt]), "\n" + prompt)

    def test_frame_can_close_in_a_later_text_block(self):
        close = "</system_instruction>"
        first = f"<system_instruction>\nHost preamble quotes the delimiter `{close}`."
        second = f"Still host context.\n{close}\n\nReview the release notes."
        self.assertEqual(
            transcripts.strip_host_wrappers_from_blocks([first, second]), ["", "\n\nReview the release notes."]
        )

    def test_prompt_can_start_or_end_inside_a_code_fence(self):
        preamble = "<system_instruction>\n~~~md\n</system_instruction>"
        prompt = "\n\n~~~\nUser example.\n~~~"
        self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt), prompt)
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([preamble, prompt]), ["", prompt])

        preamble = "<system_instruction>\nWorkspace setup.\n</system_instruction>"
        prompt = "\n\nShow this example.\n\n~~~xml\n<system-reminder>Literal sample</system-reminder>"
        self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt), prompt)
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([preamble, prompt]), ["", prompt])

    def test_wrapper_close_can_end_an_unclosed_host_fence(self):
        for wrapper in (
            "<system-reminder>\n~~~xml\nHost-only sample\n</system-reminder>",
            "<local-command-stdout>\n~~~text\nHost-only sample\n~~~</local-command-stdout>",
        ):
            for suffix in (
                "",
                "\n\n~~~\nUser sample.\n~~~",
                "\n\n~~~xml\n<system-reminder>\nUser sample.\n</system-reminder>\n~~~",
                "\n\n```xml\n<system-reminder>\nUser sample.\n</system-reminder>\n```",
            ):
                with self.subTest(wrapper=wrapper, suffix=suffix):
                    prompt = "\n\n/trackbed:qa Check the result." + suffix
                    self.assertEqual(transcripts.strip_host_wrappers(wrapper + prompt).strip(), prompt.strip())
                    self.assertEqual(transcripts.strip_host_wrappers_from_blocks([wrapper, prompt]), ["", prompt])

        wrapper = (
            "<system-reminder>\n~~~xml\n~~~</system-reminder>\nHost example.\n~~~\nHost notes.\n</system-reminder>"
        )
        self.assertEqual(transcripts.strip_host_wrappers(wrapper + prompt).strip(), prompt.strip())

        nested = (
            "<system-reminder>Outer header.\n~~~xml\n</system-reminder>\n\nLiteral sample.\n~~~\n"
            "<system-reminder>Inner reminder.</system-reminder>\nOuter host notes.</system-reminder>"
        )
        self.assertEqual(transcripts.strip_host_wrappers(nested + prompt).strip(), prompt.strip())

        nested = (
            "<local-command-stdout>\n~~~xml\n~~~</local-command-stdout>\nLiteral sample.\n"
            "</local-command-stdout>\nMore host notes.\n</local-command-stdout>"
        )
        self.assertEqual(transcripts.strip_host_wrappers(nested + prompt).strip(), prompt.strip())

    def test_separate_host_reminder_can_contain_or_follow_an_unclosed_fence(self):
        prompt = "/trackbed:qa Check the result."
        reminder = '<system-reminder source="host">\n~~~xml\nHost-only notes.\n</system-reminder>'
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([prompt, reminder]), [prompt, ""])
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([prompt, reminder, ""]), [prompt, "", ""])

        prompt += "\n\n~~~xml\n<system-reminder>Literal example</system-reminder>"
        for host in (reminder, '<system-reminder source="host">\nHost-only notes.\n</system-reminder>'):
            self.assertEqual(transcripts.strip_host_wrappers_from_blocks([prompt, host]), [prompt, ""])

    def test_complete_user_fence_can_span_transcript_blocks(self):
        start = "Explain this XML.\n\n~~~xml\n<root>"
        example = '<system-reminder source="example">\nKeep this sample.\n</system-reminder>'
        end = "</root>\n~~~\nKeep this question, too."
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([start, example, end]), [start, example, end])

    def test_recovery_checks_the_block_prefix_once(self):
        prompt = "Explain this XML.\n\n~~~xml"
        padding = " " * 8000 + "\n"
        sample = "<task-notification>Literal example</task-notification>\n" * 200
        reminder = f'{padding}<system-reminder source="host">\n~~~xml\n{sample}~~~\n</system-reminder>'
        with patch.object(transcripts, "_WHITESPACE", wraps=transcripts._WHITESPACE) as whitespace:
            actual = transcripts.strip_host_wrappers_from_blocks([prompt, reminder])
            self.assertEqual(actual, [prompt, padding])
            scanned = sum(call.args[2] - call.args[1] for call in whitespace.fullmatch.call_args_list)
            self.assertLess(scanned, 3 * len(reminder))
            block_start = len(prompt) + 1
            prefixes = [
                call
                for call in whitespace.match.call_args_list
                if call.args[1:] == (block_start, block_start + len(reminder))
            ]
            self.assertEqual(len(prefixes), 1)

    def test_fence_recovery_ignores_wrapper_openers_in_comments_and_inline_code(self):
        suffix = "\n\n~~~xml\n</system-reminder>\n\n<task-notification>Keep this sample.</task-notification>\n~~~"
        for prefix in ("<!--\n<system-reminder>\n-->", "`Before\n<system-reminder>\nAfter`"):
            with self.subTest(prefix=prefix):
                self.assertEqual(transcripts.strip_host_wrappers(prefix + suffix), prefix + suffix)

        prompt = "Explain this: <system-reminder>\n~~~xml\n<sample/>\n</system-reminder>\n\nWhat does it mean?"
        self.assertEqual(transcripts.strip_host_wrappers(prompt), prompt)
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([prompt]), [prompt])

    def test_fence_attached_wrapper_close_takes_precedence_over_user_example(self):
        host = "<local-command-stdout>\n~~~text\nHost sample.\n~~~</local-command-stdout>"
        examples = (
            ("\n", "```xml\n<local-command-stdout>\nUser sample.\n</local-command-stdout>\n```"),
            ("\n\n", "```xml\n<local-command-stdout>\nUser sample.\n</local-command-stdout>\n```"),
            ("\n", "~~~\n</local-command-stdout>\n~~~"),
            ("\n\n", "~~~\n</local-command-stdout>\n~~~"),
            ("\n\n", "~~~\n<local-command-stdout>\nUser sample.\n</local-command-stdout>\n~~~"),
            ("\n\n", "~~~\nFirst sample.\n~~~\n\n~~~\n</local-command-stdout>\n~~~"),
            ("\n", "~~~\nFirst sample.\n~~~\n\n~~~xml\n</local-command-stdout>\n~~~"),
        )
        for separator, sample in examples:
            with self.subTest(separator=separator, sample=sample):
                prompt = separator + "/trackbed:qa Review the notes.\n\n" + sample
                self.assertEqual(transcripts.strip_host_wrappers(host + prompt).strip(), prompt.strip())
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([host, prompt]), ["", prompt])

    def test_wrapper_close_uses_native_block_end_or_independent_user_fence(self):
        start = "<local-command-stdout>\n~~~xml\nHost only."
        close = "</local-command-stdout>"
        sample = "\n\n~~~python\nprint(1)\n~~~"
        prompt = "/trackbed:qa Review the notes." + sample
        for ending in ("\n", "", " "):
            for separator in ("\n", "\n\n"):
                with self.subTest(ending=ending, separator=separator):
                    preamble = start + ending + close
                    self.assertEqual(transcripts.strip_host_wrappers(preamble + separator + prompt).strip(), prompt)
                    blocks = [preamble + "   ", "Review the notes." + sample]
                    self.assertEqual(transcripts.strip_host_wrappers_from_blocks(blocks), ["   ", blocks[1]])

        for ending in ("", "More host text. "):
            nested = start + " " + close + "\n\n/trackbed:ignored Host-only example.\n" + ending + close
            self.assertEqual(transcripts.strip_host_wrappers(nested + "\n\n" + prompt).strip(), prompt)

        preamble = start + close
        typed = "\n\n" + prompt + f"\n\n<!--\n{close}\n-->"
        self.assertEqual(transcripts.strip_host_wrappers(preamble + typed).strip(), typed.strip())
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([preamble, typed]), ["", typed])

        mixed = f"\n\n/trackbed:qa Review the notes.\n\n~~~\nFirst sample.\n~~~\n\n```xml\n{close}\n```"
        self.assertEqual(transcripts.strip_host_wrappers(preamble + mixed).strip(), mixed.strip())
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([preamble, mixed]), ["", mixed])

    def test_complete_stdout_fence_keeps_sample_closing_tags_inside_host_output(self):
        close = "</local-command-stdout>"
        sample = f"<local-command-stdout>\n~~~xml\nHost header.\n{close}\n/trackbed:ignored Host-only command.\n"
        prompt = "\n\n/trackbed:qa Review the notes."
        cases = (
            (sample + f"~~~~\n~~~{close}", prompt),
            (sample + f"~~~\nHost tail.\n{close}", prompt + "\n\n~~~\nUser sample.\n~~~"),
            (sample + f"~~~\nHost tail.\n{close}", prompt[1:] + "\n\n~~~\nUser sample.\n~~~"),
            (sample + f"~~~\nHost tail.\n{close}", prompt + "\n\n~~~\nUnfinished user sample."),
        )
        for host, user in cases:
            with self.subTest(host=host):
                self.assertEqual(transcripts.strip_host_wrappers(host + user).strip(), user.strip())
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([host, user]), ["", user])

    def test_stdout_recovery_distinguishes_host_closes_from_user_fences(self):
        close = "</local-command-stdout>"
        host = "<local-command-stdout>\n~~~xml\nHost header."
        ignored = "/trackbed:ignored Host-only example."
        command = "/trackbed:qa Review the notes."
        sample = f"\n\n~~~\n{close}\n~~~"
        unfinished = "\n\n~~~\nUnfinished user sample."
        cases = (
            (f"{host}\n{close}\n{ignored}\n~~~{close}", "\n" + command + "\n\n~~~\nUser sample.\n~~~"),
            (
                f"{host}\n> <local-command-stdout>Example.{close}\n{ignored}\n~~~{close}",
                "\n" + command + "\n\n~~~xml\nUser sample.\n~~~",
            ),
            (f"{host}\n~~~{close}\n{ignored}\n~~~\nHost tail.\n{close}", "\n\n" + command + unfinished),
            (f"{host}\n{close}", "\n" + command + sample + unfinished),
            (f"{host}\n{close}", "\n\n" + command + sample + unfinished),
            (f"{host}\n~~~{close}", "\n\n" + command + sample + unfinished),
            (f"{host}{close}", "\n\n" + command + "\n\n~~~\nUser sample.\n~~~" + unfinished),
            (f"{host}\n{close}", "\n\n" + command + f"\n\n~~~{close}\nUser sample.\n~~~"),
        )
        for before, prompt in cases:
            with self.subTest(before=before, prompt=prompt):
                self.assertEqual(transcripts.strip_host_wrappers(before + prompt).strip(), prompt.strip())
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([before, prompt]), ["", prompt])

    def test_nested_wrapper_recovery_reuses_expired_fence_successors(self):
        close = "</local-command-stdout>"
        count = 200
        example = f"<local-command-stdout>\n- ~~~xml\n  {close}\n\n  ~~~\n  User sample.\n  ~~~\n\n"
        blocks = [example] * count + [close + "\n"] * count + ["Keep this prompt."]
        with patch.object(transcripts, "_paired_fence_end", wraps=transcripts._paired_fence_end) as pair:
            self.assertEqual(
                transcripts.strip_host_wrappers_from_blocks(blocks), [""] * (2 * count - 1) + ["\n", blocks[-1]]
            )
        self.assertLessEqual(pair.call_count, 4 * count)

    def test_advancing_expired_fence_pairs_bounds_cached_reads(self):
        class CountingSuccessors(dict):
            reads = 0

            def __getitem__(self, end):
                self.reads += 1
                return super().__getitem__(end)

        count = 200
        pairs = [(2 * index, 2 * index + 1) for index in range(count)]
        following = {end: pairs[index + 1] for index, (_, end) in enumerate(pairs[:-1])}
        successors = CountingSuccessors()
        for pair in pairs[:-1]:
            self.assertEqual(transcripts._advance_fence_pair(pair, pairs[-1][0], successors, following.get), pairs[-1])
        self.assertLessEqual(successors.reads, 2 * count)

    def test_recovery_classifies_shared_fence_lines_once(self):
        prompt = "\n\n/trackbed:qa Review the notes."
        padding = " " * 8000
        cases = (
            (
                "<system-reminder>\n~~~~xml\n"
                + "</system-reminder>\n\n<task-notification>Literal example</task-notification>\n" * 200,
                "~~~text " + padding + "x\n~~~~\n</system-reminder>",
            ),
            (
                "<system_instruction>\n~~~xml\n" + "~~~</system_instruction>\nHost-only notes.\n" * 200 + "~~~\n\n",
                "~~~" + padding + "\n~~~\n</system_instruction>",
            ),
        )
        for prefix, suffix in cases:
            with self.subTest(host=prefix.splitlines()[0]):
                with patch.object(transcripts, "_fence_line", wraps=transcripts._fence_line) as fence_line:
                    self.assertEqual(transcripts.strip_host_wrappers(prefix + suffix + prompt).strip(), prompt.strip())
                    parses = [call for call in fence_line.call_args_list if call.args[1] == len(prefix)]
                    self.assertEqual(len(parses), 1)

    def test_host_wrappers_can_touch_blockquoted_text(self):
        prompt = "\n\n/trackbed:qa Check the result."
        for tag in ("system_instruction", "local-command-stdout"):
            wrapper = f"<{tag}>Header.\n> Host-only quoted payload.</{tag}>"
            self.assertEqual(transcripts.strip_host_wrappers(wrapper + prompt).strip(), prompt.strip())
            wrapper = f"<{tag}>Header.\n> Explain the marker (<{tag}>).\n> Host-only quoted payload.</{tag}>"
            self.assertEqual(transcripts.strip_host_wrappers(wrapper + prompt).strip(), prompt.strip())

        quote = "> Keep quoted text."
        reminder = '<system-reminder source="host">\nHost-only notes.\n</system-reminder>'
        self.assertEqual(transcripts.strip_host_wrappers(quote + reminder).strip(), quote)
        for tag in ("system_instruction", "system-reminder"):
            for separation in ("", "\n> "):
                example = f"> <{tag}>{separation}Quoted wrapper.</{tag}>"
                host = f"<{tag}>Header.\n{example}\nHost-only notes.\n</{tag}>"
                with self.subTest(tag=tag, separation=separation):
                    self.assertEqual(transcripts.strip_host_wrappers(host + prompt).strip(), prompt.strip())

    def test_user_wrapper_examples_enclosed_in_quotes_are_kept(self):
        examples = (
            "<system-reminder>first sample</system-reminder> and <system-reminder>second sample</system-reminder>"
        )
        for prompt in (
            'Explain this XML: "<system-reminder>Literal example.</system-reminder>".',
            "Explain this XML: “<system-reminder>Literal example.</system-reminder>”.",
            "- - > <system-reminder>Literal example.</system-reminder>",
            f'Explain "{examples}".',
            rf'Show \" and then explain "{examples}".',
            f"Explain “{examples}”.",
            f"It's a sample: 'compare {examples}'.",
        ):
            with self.subTest(prompt=prompt):
                self.assertEqual(transcripts.strip_host_wrappers(prompt), prompt)
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([prompt]), [prompt])
                reminder = '<system-reminder source="host">Background notes</system-reminder>'
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([prompt, reminder]), [prompt, ""])

    def test_host_comment_does_not_close_a_conductor_frame(self):
        close = "</system_instruction>"
        first = f"<system_instruction>\n<!-- Example delimiter:\n{close}"
        second = f"/trackbed:qa Host-only example.\n-->\n{close}\n\nReview the release notes."
        self.assertEqual(
            transcripts.strip_host_wrappers_from_blocks([first, second]), ["", "\n\nReview the release notes."]
        )

        first = f"<system_instruction>\nShow `<!--` in inline code.\n{close}"
        second = f"/trackbed:qa Keep this line.\n{close}\n\nKeep the closing example."
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([first, second]), ["", second])

        first = "<local-command-stdout>\nShow the marker <!--\n</local-command-stdout>"
        second = "Explain `-->` and keep this sentence."
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([first, second]), ["", second])

        first = f"<system_instruction>\n> <!-- Host excerpt\n{close}"
        second = "\n\n/trackbed:qa Explain the closing marker.\n-->\nKeep this sentence."
        self.assertEqual(transcripts.strip_host_wrappers(first + second), second)

        host = f"<system_instruction>Header.\n<!-- `Label.\n{close}\n/trackbed:qa Host example.\n-->`.\n{close}"
        self.assertEqual(transcripts.strip_host_wrappers(host + second), second)

        for ending in ("Host-only notes `html -->`", "Host-only notes `\n-->\n`"):
            host = f"<system_instruction>\n<!-- Label.\n{close}\n\n{ending}\nHost tail.\n{close}"
            self.assertEqual(transcripts.strip_host_wrappers(host + second), second)
            self.assertEqual(transcripts.strip_host_wrappers_from_blocks([host, second]), ["", second])

        host = f"<system_instruction>To start an HTML comment, type <!--\n{close}"
        second = "\n\n/trackbed:qa Check the revised page.\n\n<!-- user comment -->"
        self.assertEqual(transcripts.strip_host_wrappers(host + second), second)
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([host, second]), ["", second])

        host = f"<system_instruction>\n<!--\n{close}\n\nHost only. Show <!-- here\n-->\n{close}"
        self.assertEqual(transcripts.strip_host_wrappers(host + second), second)

    def test_comment_recovery_uses_genuine_closes_and_quote_boundaries(self):
        close = "</system_instruction>"
        prompt = "\n\n/trackbed:qa Review the notes."
        marker = f"<system_instruction>To start an HTML comment, type <!--\n{close}"
        sample = f"{close}\n\n/trackbed:ignored Host-only command.\n"
        cases = (
            (marker, prompt + f"\nExplain `-->` and this tag ({close})."),
            (marker, prompt + f"\nExplain `-->` and this tag \\{close}."),
            (marker, prompt + f'\nExplain `-->` and this tag "{close}".'),
            (marker, prompt + f"\nExplain `-->` and this quoted tag.\n> {close}"),
            (f"<system_instruction>\n<!--\n~~~xml\n> -->\n~~~\n{sample}-->\n{close}", prompt),
            (f"<system_instruction>\n<!--\n> `-->`\n{sample}-->\n{close}", prompt),
            (f"<system_instruction>Host comment. <!--\n{sample}<!-- label -->\n{close}", prompt),
            (marker, prompt + f"\n\n<!-- user comment -->\n\n> <system_instruction>Example.{close}"),
            (marker, prompt + f"\n\n<!-- user comment -->\n\nExplain {close} here."),
            (marker, prompt + "\n\n> -->\n\nExplain --> after this quote."),
            (f"<system_instruction>\n<!-- Host comment\n> -->\n{close}", prompt + "\n\n<!-- user comment -->"),
            (f"<system_instruction>\n<!-- Host comment\n{sample}> -->\n{close}", prompt),
            (f"<system_instruction>\n<!-- Host comment\n{sample}> -->\nHost context.\n-->\n{close}", prompt),
            (f"<system_instruction>Host comment. <!--\n{sample}<!-- label -->\nHost tail.\n{close}", prompt),
            (f"<system_instruction>Host comment. <!--\n{sample}<!-- label -->\n> Host tail.{close}", prompt),
            (f"<system_instruction>Host comment. <!--\n> Example.{sample}<!-- label -->\nHost tail.\n{close}", prompt),
            (
                f"<system_instruction>Host comment. <!--\n{close} is a marker.\n<!-- label --> Host tail.\n{close}",
                prompt,
            ),
        )
        for host, user in cases:
            with self.subTest(host=host):
                self.assertEqual(transcripts.strip_host_wrappers(host + user), user)
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([host, user]), ["", user])

        reminder = (
            '<system-reminder source="host">Host comment. <!--\nExplain </system-reminder> here.\n'
            "<!-- label -->\nHost tail.\n</system-reminder>"
        )
        self.assertEqual(transcripts.strip_host_wrappers(reminder + prompt).strip(), prompt.strip())
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([reminder, prompt]), ["", prompt])

    def test_legacy_and_framed_closes_respect_the_prompt_separator(self):
        close = "</system_instruction>"
        command = " /trackbed:qa Review the release notes."
        literal = f"\n\nExplain the literal closing tag:\n{close}\nKeep this."
        suffixes = (
            (f"\nWorkspace setup\n{close}", command),
            (f"\nWorkspace setup\n{close}", " Review the release notes."),
            (f"\nWorkspace setup{close}", command),
            (f"\nWorkspace setup {close}", "\n\n" + command.strip()),
            (f"\nWorkspace setup{close}", literal),
            (f"Conductor quotes <system_instruction> here.\n{close}", "\n\n" + command.strip()),
        )
        for host, prompt in suffixes:
            with self.subTest(host=host):
                wrapped = f"<system_instruction>{host}{prompt}"
                self.assertEqual(transcripts.strip_host_wrappers(wrapped), prompt)
                self.assertEqual(transcripts.strip_host_wrappers(wrapped, truncated=True), prompt)

        for separator in ("\n", "\n\n"):
            repeated = f"<system_instruction>\nWorkspace setup{close}{separator}" * 200
            with patch.object(transcripts, "_starts_line", wraps=transcripts._starts_line) as line_check:
                self.assertEqual(transcripts.strip_host_wrappers(repeated + command).strip(), command.strip())
                self.assertLessEqual(line_check.call_count, 2 * 200)

    def test_same_line_host_examples_do_not_close_a_later_line_framed_wrapper(self):
        close = "</system_instruction>"
        prompt = "\nReview the release notes."
        for example in ("/usr/bin is a path.", "$PATH is a variable.", "/trackbed:qa is a skill."):
            with self.subTest(example=example):
                wrapped = f"<system_instruction>\n{close} {example}\nHost context.\n{close}{prompt}"
                self.assertEqual(transcripts.strip_host_wrappers(wrapped), prompt)

        legacy = f"<system_instruction>\n{close} is the closing tag.\nHost-only notes.{close}"
        self.assertEqual(transcripts.strip_host_wrappers(legacy + "\n" + prompt), "\n" + prompt)

        compact = f"<system_instruction>Mention <system_instruction> as a tag.\n{close}"
        prompt = f"\n/trackbed:qa Explain this marker:\n{close}\n\nKeep this."
        self.assertEqual(transcripts.strip_host_wrappers(compact + prompt), prompt)

    def test_escaped_local_wrapper_markers_cannot_consume_a_prompt(self):
        host = "<local-command-stderr>Quote \\<local-command-stderr>.</local-command-stderr>"
        prompt = "\n/trackbed:qa Check this.\n\\</local-command-stderr>\nKeep this."
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks([host, prompt]), ["", prompt])

        blocks = [
            "Explain this \\<system-reminder> marker.",
            "/trackbed:qa Check this.",
            "<system-reminder>Host</system-reminder>",
        ]
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks(blocks), [*blocks[:2], ""])

    def test_literal_wrapper_tags_with_backticks_preserve_the_prompt(self):
        for prompt in (
            "An unmatched ` before `<system-reminder>` or `</system-reminder>`.",
            "An unmatched ` before `<system-reminder>example</system-reminder>`.",
            r"Explain \`<system-reminder>\` and \`</system-reminder>\` as literal tags.",
        ):
            with self.subTest(prompt=prompt):
                preamble = "<system_instruction>\nWorkspace setup.\n</system_instruction>\n\n"
                self.assertEqual(transcripts.strip_host_wrappers(preamble + prompt), "\n\n" + prompt)

        for payload in ("Host-only notes.", "`Host-only notes.`"):
            prompt = f"Explain `x`<system-reminder>{payload}</system-reminder> and `y`."
            self.assertEqual(transcripts.strip_host_wrappers(prompt), "Explain `x`  and `y`.")

    def test_trailing_reminder_can_mention_a_bare_opener(self):
        prompt = "Review the release notes."
        for reminder in (
            "<system-reminder>Host example uses <system-reminder> as a bare tag.</system-reminder>",
            "<system-reminder><system-reminder>Nested notes</system-reminder>Then host text</system-reminder>",
        ):
            self.assertEqual(transcripts.strip_host_wrappers_from_blocks([prompt, reminder]), [prompt, ""])

    def test_literal_opener_keeps_the_later_reminders_own_close(self):
        reminder = '<system-reminder source="host">Background notes</system-reminder>'
        for prompt in (
            "Explain the transcript tag (<system-reminder>). Keep the example.",
            "Explain the tag:\n<system-reminder>\nKeep the example.",
        ):
            with self.subTest(prompt=prompt):
                self.assertEqual(transcripts.strip_host_wrappers(prompt + "\n" + reminder), prompt + "\n ")
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([prompt, reminder]), [prompt, ""])

    def test_inline_code_does_not_absorb_a_host_reminder(self):
        for payload in ("Host-only notes.", "\nHost-only notes.\n"):
            reminder = f'<system-reminder source="host">{payload}</system-reminder>'
            self.assertEqual(transcripts.strip_host_wrappers(f"Explain `x`{reminder}`y`."), "Explain `x` `y`.")

        prompt = "Explain the ` key."
        blocks = [prompt, "<system-reminder>Use `git status` first.</system-reminder>"]
        self.assertEqual(transcripts.strip_host_wrappers(blocks).strip(), prompt)
        self.assertEqual(transcripts.strip_host_wrappers_from_blocks(blocks), [prompt, ""])

        reminder = '<system-reminder source="host">\nUse `git status` first.\n</system-reminder>'
        self.assertEqual(transcripts.strip_host_wrappers(f"{prompt}\n{reminder}").strip(), prompt)
        example = 'Explain this XML: `\n<system-reminder source="host">\nExample\n</system-reminder>\n`.'
        self.assertEqual(transcripts.strip_host_wrappers(example), example)

    def test_inline_recovery_keeps_separately_quoted_wrapper_markers(self):
        opener = '<system-reminder source="example">'
        close = "</system-reminder>"
        examples = (
            f"Explain ``before\n{opener}\nquoted sample``\n\nKeep this sentence.\n{close}\nWhat does it mean?",
            f"Compare `before\n{opener}\nquoted sample` with `after\n{close}\nother sample`.",
            f"Compare ``before\n{opener}\nquoted sample`` with ``other sample``.\nKeep this sentence.\n{close}",
        )
        for prompt in examples:
            with self.subTest(prompt=prompt):
                self.assertEqual(transcripts.strip_host_wrappers(prompt), prompt)
                self.assertEqual(transcripts.strip_host_wrappers_from_blocks([prompt]), [prompt])
        wrapper = f"{opener}\nHost-only notes.\n`before\n{opener}\nquoted sample`\n{close}"
        self.assertEqual(
            transcripts.strip_host_wrappers(wrapper + "\n\nReview the notes.").strip(), "Review the notes."
        )

    def test_alternate_fence_alignment_is_indexed_once(self):
        close = "</system_instruction>"
        start = f"<system_instruction>\n~~~xml\n{close}"
        prompt = "\nReview the notes.\n\n" + "~~~\nExample.\n~~~\n\n" * 200 + f"{close}\nKeep this.\n" * 200
        containing = transcripts._CodeRegions.containing
        with patch.object(transcripts._CodeRegions, "containing", autospec=True, side_effect=containing) as lookup:
            self.assertEqual(transcripts.strip_host_wrappers(start + prompt), prompt)
            self.assertLess(lookup.call_count, 8 * 200)

    def test_incomplete_wrapper_with_padding_keeps_the_prompt(self):
        text = "Explain `x`.\n<system-reminder" + " " * 16_000 + "\n"
        self.assertEqual(transcripts.strip_host_wrappers(text), text)

    def test_nested_attached_close_and_backslash_inside_user_code(self):
        close = "</system_instruction>"
        prompt = "\n\n/trackbed:qa Check the revised page."
        host = f"<system_instruction>\n<system_instruction>\n~~~xml\nHost sample\n~~~{close}\n\nHost sentinel"
        self.assertEqual(transcripts.strip_host_wrappers(f"{host}\n{close}{prompt}"), prompt)
        self.assertEqual(transcripts.strip_host_wrappers(host, truncated=True), "")
        list_host = f"<system_instruction>\n1. Example\n   ~~~text\n   Host sample.\n   ~~~{close}"
        self.assertEqual(transcripts.strip_host_wrappers(list_host + prompt, truncated=True), prompt)
        inline_prompt = "\n/trackbed:qa Explain `C:\\`, needle."
        leading = f"<system_instruction>Stray `\n{close}"
        self.assertEqual(transcripts.strip_host_wrappers(leading + inline_prompt, truncated=True), inline_prompt)

    def test_many_quoted_examples_do_not_restart_the_code_scan(self):
        marker = "</system_instruction>"
        messages = (
            "Explain these examples.\n\n" + (f"~~~xml\n~~~{marker}\nExample\n~~~\n\n" * 200),
            "<system_instruction>\n" + (f"`line\n{marker}\n``` linetail`\n\n" * 200),
        )
        with patch.object(transcripts, "_fence_spans", wraps=transcripts._fence_spans) as scan:
            self.assertEqual(transcripts.strip_host_wrappers(messages[0]), messages[0])
            self.assertEqual(transcripts.strip_host_wrappers(messages[1], truncated=True), "")
            self.assertEqual([call.args[0] for call in scan.call_args_list], list(messages))

    def test_many_completed_fences_share_the_recovery_work(self):
        close = "</system_instruction>"
        prompt = "\n\nReview the release notes."
        example = f"~~~\n{close}\n\nHost example.\n~~~\n\n"
        wrapped = f"<system_instruction>\n{example * 200}{close}{prompt}"
        with patch.object(transcripts, "_fence_line", wraps=transcripts._fence_line) as lines:
            self.assertEqual(transcripts.strip_host_wrappers(wrapped), prompt)
            self.assertLess(lines.call_count, 4 * 200)

    def test_repeated_unmatched_markup_does_not_rescan_the_same_prefix(self):
        prompt = "Explain the examples. " + "<system-reminder>literal " * 200
        with patch.object(transcripts, "_WHITESPACE", wraps=transcripts._WHITESPACE) as whitespace:
            self.assertEqual(transcripts.strip_host_wrappers(prompt), prompt)
            self.assertEqual(whitespace.fullmatch.call_count, 1)

        prompt = "Pasted log:\n" + "<system-reminder>\n" * 200
        host = "<system-reminder>Host quotes <system-reminder> inline.</system-reminder>"
        with patch.object(transcripts, "_BLANK_LINE", wraps=transcripts._BLANK_LINE) as blank_lines:
            self.assertEqual(transcripts.strip_host_wrappers(prompt + "\n" + host), prompt + "\n ")
            self.assertEqual(transcripts.strip_host_wrappers_from_blocks([prompt, host]), [prompt, ""])
            self.assertLessEqual(blank_lines.search.call_count, 1)

        close = "</system_instruction>"
        preamble = "<system_instruction>\n> Explain " + f"x{close} quoted text " * 200 + f"\n{close}"
        suffix = "\n\nReview the release notes."
        with patch.object(transcripts, "_QUOTE_LINE", wraps=transcripts._QUOTE_LINE) as quotes:
            self.assertEqual(transcripts.strip_host_wrappers(preamble + suffix), suffix)
            self.assertLess(sum(len(call.args[0]) for call in quotes.finditer.call_args_list), 2 * len(preamble))

    def test_tool_calls_keep_names_inputs_and_ids(self):
        arguments = {"file_path": "src/example.py"}
        block = {"type": "tool_use", "name": "Read", "id": "c1", "input": arguments}
        message = {"content": [block, {"type": "text", "text": "Reading"}]}
        for platform, event in (
            ("claude", {"type": "assistant", "message": message}),
            ("cursor", {"role": "assistant", "message": message}),
            (
                "codex",
                {
                    "type": "response_item",
                    "payload": {
                        "type": "function_call",
                        "name": "Read",
                        "call_id": "c1",
                        "arguments": json.dumps(arguments),
                    },
                },
            ),
        ):
            with self.subTest(platform=platform):
                expected = json.dumps(arguments) if platform == "codex" else arguments
                self.assertEqual(transcripts.tool_calls(event, platform), [("Read", expected, "c1")])

    def test_codex_commands_support_argument_and_action_forms(self):
        self.assertEqual(transcripts.codex_command({"arguments": '{"cmd": "pytest -q"}'}), "pytest -q")
        action = {"command": ["/bin/bash", "-lc", "printf '%s' 'two words'"]}
        self.assertEqual(transcripts.codex_command({"arguments": "malformed", "action": action}), action["command"][2])
        vector = ["printf", "%s", "literal; npm test"]
        self.assertEqual(list(transcripts.shell_segments(transcripts.shell_command(vector))), [vector])

    def test_shell_segments_keep_quoted_and_escaped_operators_in_arguments(self):
        command = r"""printf '%s' ';' "a&&b" a\|b && (pytest -q) # ignore ; npm lint
cat path 2>&1
cat</repo/skills/demo/SKILL.md"""
        self.assertEqual(
            list(transcripts.shell_segments(command)),
            [
                ["printf", "%s", ";", "a&&b", "a|b"],
                ["pytest", "-q"],
                ["cat", "path", "2", ">&", "1"],
                ["cat", "<", "/repo/skills/demo/SKILL.md"],
            ],
        )
        self.assertEqual(list(transcripts.shell_segments("pytest && echo 'unterminated; npm test")), [])

    def test_shell_segments_handle_line_continuations_and_escaped_comment_boundaries(self):
        command = "npm " + "\\" + "\n" + r""" ci && printf '%s' one\ #literal && go te""" + "\\" + "\n" + "st ./..."
        self.assertEqual(
            list(transcripts.shell_segments(command)),
            [["npm", "ci"], ["printf", "%s", "one #literal"], ["go", "test", "./..."]],
        )

    def test_shell_segments_keep_quoted_redirects_and_skip_heredoc_bodies(self):
        command = """cat <<-'EOF' <<"OTHER"
	This isn't a command
	pytest
	EOF
sh -c 'fake
OTHER
npm install >test && printf '%s' '>'"""
        self.assertEqual(
            list(transcripts.shell_segments(command, include_redirections=False)),
            [["cat"], ["npm", "install"], ["printf", "%s", ">"]],
        )
        self.assertEqual(
            list(transcripts.shell_segments(command)),
            [["cat", "<<-", "EOF", "<<", "OTHER"], ["npm", "install", ">", "test"], ["printf", "%s", ">"]],
        )

    def test_discovery_respects_relocated_stores_and_deduplicates_codex_roots(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp).resolve()
            claude = home / "claude-config"
            codex = home / "codex-config"
            fallback = home / ".agents" / "sessions"
            events = (
                (claude / "projects" / "-work-repo" / "session.jsonl", 10),
                (claude / "projects" / "-work-repo" / "subagents" / "agent.jsonl", 20),
                (claude / "projects" / "-work-neighbor" / "session.jsonl", 20),
                (codex / "sessions" / "session.jsonl", 20),
                (fallback / "nested" / "rollout.jsonl", 30),
                (fallback / "expired.jsonl", 1),
            )
            for path, timestamp in events:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                os.utime(path, (timestamp, timestamp))
            env = {"HOME": str(home), "CLAUDE_CONFIG_DIR": str(claude), "CODEX_HOME": str(codex)}
            with patch.dict(os.environ, env):
                self.assertEqual(
                    transcripts.discover(["/work/repo"], 5),
                    [(30, "codex", events[4][0]), (20, "codex", events[3][0]), (10, "claude", events[0][0])],
                )
                with patch.dict(os.environ, {"CODEX_HOME": str(fallback.parent)}):
                    self.assertEqual(
                        transcripts.discover([], 5, platform="codex"),
                        [(30, "codex", events[4][0])],
                    )


if __name__ == "__main__":
    unittest.main()

import { component, RuneApp, RuneHostFn } from "@just-be/effect-rune";
import { Effect, Schema as S, Stream } from "effect";
import { Command, Subscription, UiSchema } from "effect/ui";

const Settings = S.Struct({
  pause_ms: S.Number,
  word_limit: S.Number,
  fixes_per_pause: S.Number,
  edit_units: S.Number,
  passive_hints: S.Boolean,
});
const Host = S.Struct({
  setup: S.Boolean,
  settings: Settings,
  ready: S.Boolean,
  trusted: S.Boolean,
  enabled: S.Boolean,
  busy: S.Boolean,
  apple_autocorrect: S.NullOr(S.Boolean),
  status: S.String,
  result: S.NullOr(S.Tuple([S.String, S.Number])),
  checked: S.String,
  protected_words: S.Array(S.String),
  saving_words: S.Boolean,
  word_status: S.String,
});
const Step = S.Literals(["practice", "access", "ready"]);
const Model = S.Struct({
  step: Step,
  adjusting: S.Boolean,
  host: Host,
  draft: S.String,
  word: S.String,
  words: S.Boolean,
  confirm: S.Boolean,
  preview: S.Boolean,
  error: S.String,
});
const Action = UiSchema.TaggedEnum({
  Setup: { open: S.Boolean },
  Configure: { settings: Settings },
  Enable: { on: S.Boolean },
  Permission: {},
  KeyboardSettings: {},
  Check: { text: S.String },
  Copy: { text: S.String },
  Protect: { word: S.String },
  Remove: { word: S.String },
  Clear: {},
});
const Msg = UiSchema.TaggedEnum({
  Navigate: { step: Step },
  Adjust: {},
  Updated: { host: Host },
  Failed: {},
  Sent: {},
  Send: { action: Action },
  Draft: { text: S.String },
  Word: { text: S.String },
  Words: { open: S.Boolean },
  Confirm: { open: S.Boolean },
});
const dispatch = RuneHostFn.make("dispatch", { args: Action, success: S.Null });
const send = Command.make("TinyType/send", { args: { action: Action } }, ({ action }) =>
  dispatch(action).pipe(
    Effect.as(Msg.Sent()),
    Effect.catch(() => Effect.succeed(Msg.Failed()))
  )
);
const updates = RuneHostFn.stream("updates", { item: Host });
declare const tinytype: {
  host: unknown;
  scene: string | null;
  example: string;
  defaults: typeof Settings.Type;
};
const example = tinytype.example;
const initial = S.decodeUnknownSync(Host)(tinytype.host);

const TinyType = component({ name: "TinyType", model: Model, message: Msg }).make({
  init: () => ({
    host: initial,
    step:
      tinytype.scene === "setup-ready"
        ? "ready"
        : ["setup-access", "setup-allowed"].includes(tinytype.scene ?? "")
          ? "access"
          : "practice",
    adjusting: tinytype.scene === "typing-settings",
    draft: example,
    preview: initial.result !== null,
    error: "",
    words: tinytype.scene?.startsWith("protected-words") ?? false,
    confirm: tinytype.scene === "protected-words-clear",
    word: tinytype.scene === "protected-words-error" ? "two words" : "",
  }),
  subscriptions: () => [
    tinytype.scene === null &&
      Subscription.make(
        "host",
        updates().pipe(
          Stream.map((host) => Msg.Updated({ host })),
          Stream.catch(() => Stream.succeed(Msg.Failed()))
        )
      ),
  ],
  update: {
    Navigate: ($, { step }) => $.evolve({ step }).viewTransition(),
    Adjust: ({ model }) => ({ ...model, adjusting: !model.adjusting }),
    Updated: ($, { host }) =>
      $.evolve({
        host,
        word: host.protected_words.length > $.model.host.protected_words.length ? "" : $.model.word,
      }).viewTransition(host.setup ? [] : ["instant"]),
    Failed: ({ model }) => ({
      ...model,
      error: "TinyType couldn’t reach the native host. Quit and reopen the app.",
    }),
    Sent: ({ model }) => model,
    Send: ($, { action }) =>
      $.set({
        ...$.model,
        confirm: false,
        step: action._tag === "Setup" && action.open ? "practice" : $.model.step,
        draft: action._tag === "Check" ? action.text : $.model.draft,
        preview: action._tag === "Check" || $.model.preview,
      }).run(send.make({ action })),
    Draft: ({ model }, { text }) => ({ ...model, draft: text, preview: false }),
    Word: ({ model }, { text }) => ({ ...model, word: text }),
    Words: ({ model }, { open }) => ({ ...model, words: open, confirm: false }),
    Confirm: ({ model }, { open }) => ({ ...model, confirm: open }),
  },
  view: (h, m) => {
    const s = m.host;
    const locked = !s.ready || s.saving_words || !!m.error;
    const button = (
      key: string,
      label: string,
      message: typeof Msg.Type,
      disabled = false,
      primary = false
    ) =>
      h.kit.button
        .key(key)
        .prop("label", label)
        .prop("disabled", disabled)
        .prop("variant", primary ? "contrast" : "neutral")
        .on("press", message);
    const caption = (text: string) => h.text.style({ size: 13, color: "muted" }).children(text);
    const title = (text: string) => h.text.style({ size: 26, weight: "semibold" }).children(text);
    const row = () => h.row.style({ w: "full", gap: 12, align: "center" });
    const card = () =>
      h.col.style({ w: "full", gap: 12, pad: 16, radius: "lg", fill: "card", border: 1 });
    const page = h.col.style({ w: "full", h: "full", px: 32, py: 28, gap: 16, fill: "bg" });
    const request = (action: typeof Action.Type) => Msg.Send({ action });
    if (m.words) {
      const protect = request(Action.Protect({ word: m.word.trim() }));
      return page.key("words").children(
        row()
          .style({ justify: "between" })
          .children(
            title("Protected words"),
            button("words-back", "Back to TinyType", Msg.Words({ open: false }))
          ),
        caption(
          "Never change these words, in any letter case. Saved only on this Mac and kept when you quit."
        ),
        row()
          .style({ align: "end" })
          .children(
            h.kit.textField
              .key("protected-word-input")
              .style({ grow: 1, minW: 0 })
              .prop("label", "Word to protect")
              .prop("value", m.word)
              .prop("placeholder", "e.g. Zotero")
              .prop("disabled", locked)
              .on("change", (text) => Msg.Word({ text }))
              .on("submit", protect),
            button(
              "protect-word",
              s.saving_words ? "Saving..." : "Protect word",
              protect,
              locked || !m.word.trim(),
              true
            )
          ),
        caption("One English word, up to 64 letters. Straight apostrophes are allowed."),
        h.text.key("word-status").children(m.error || (s.ready ? s.word_status : s.status)),
        caption(
          "Protected words are skipped in typing and sentence checks. Protecting an ordinary word such as form also skips useful contextual fixes."
        ),
        caption(`${s.protected_words.length} of 1,000 words`),
        h.col.style({ scroll: "y", grow: 1, minH: 0, gap: 8, w: "full" }).children(
          ...(s.protected_words.length
            ? s.protected_words.map((word, i) =>
                row()
                  .key(word)
                  .style({ px: 16, py: 10, fill: "card", radius: "lg", border: 1 })
                  .children(
                    h.text.style({ grow: 1, minW: 0 }).children(word),
                    button(
                      `remove-word-${i}`,
                      "Remove",
                      request(Action.Remove({ word })),
                      locked
                    ).style({ label: `Remove ${word}` })
                  )
              )
            : [
                h.text.children("No protected words yet"),
                caption("Add names, jargon, or words you intentionally spell differently."),
              ])
        ),
        m.confirm
          ? h.col
              .style({ gap: 10 })
              .children(
                caption("Remove every saved word? Undo's temporary ignores last until quit."),
                row().children(
                  button(
                    "confirm-clear-words",
                    "Remove all saved words",
                    request(Action.Clear()),
                    locked
                  ),
                  button("cancel-clear-words", "Cancel", Msg.Confirm({ open: false }))
                )
              )
          : button(
              "clear-words",
              "Clear saved list...",
              Msg.Confirm({ open: true }),
              locked || !s.protected_words.length
            ),
        caption("Undo is separate. It never adds words to this saved list.")
      );
    }
    const result = m.preview && s.checked === m.draft ? s.result : null;
    const draft = h.kit.textArea
      .key("draft")
      .prop("label", s.setup ? "Sentence to check" : "Try a sentence")
      .prop("value", m.draft)
      .prop("rows", 3)
      .on("change", (text) => Msg.Draft({ text }));
    const check = button(
      "check",
      s.busy ? "Checking..." : result ? "Check again" : "Check sentence",
      request(Action.Check({ text: m.draft })),
      locked || s.busy || !m.draft.trim() || m.draft.length > 16384,
      true
    );
    const status = h.text.key("status").children(m.error || s.status);
    const count = !result
      ? "Corrected text"
      : result[1] === 0
        ? "No changes suggested"
        : `${result[1]} suggested correction${result[1] === 1 ? "" : "s"}`;
    const keyboard = button(
      "keyboard-settings",
      "Keyboard settings",
      request(Action.KeyboardSettings()),
      !s.ready
    );
    if (s.setup) {
      const practice = m.step === "practice";
      const access = m.step === "access";
      const finish = request(Action.Setup({ open: false }));
      const arrival = { enter: "fade slide-up:8 spring:0.34", exit: "none" } as const;
      const sample = (key: string, label: string, text: string) =>
        button(
          `example-${key}`,
          label,
          request(Action.Check({ text })),
          locked || s.busy,
          m.draft === text
        ).style({ label: `Check ${label} example${m.draft === text ? ", selected" : ""}` });
      return page
        .key("onboarding")
        .style({ scroll: "y" })
        .children(
          row()
            .style({ justify: "between" })
            .children(
              practice
                ? caption("TinyType")
                : button("back", "Back", Msg.Navigate({ step: access ? "practice" : "access" })),
              caption(
                practice ? "1 of 3  ·  Try it" : access ? "2 of 3  ·  Set up" : "3 of 3  ·  Ready"
              ),
              practice
                ? button("skip", "Skip example", Msg.Navigate({ step: "access" }))
                : caption("TinyType")
            ),
          h.col
            .key(m.step)
            .style({ w: "full", grow: 1, justify: "center", gap: 18, px: 36, ...arrival })
            .children(
              ...(practice
                ? [
                    title("Fix typos. Keep your words."),
                    caption("Correct English spelling and wrong-word mix-ups. Try it here first."),
                    card().children(
                      caption("Choose an example to check it"),
                      row().children(
                        sample("spelling", "Spelling", "I did not recieve it."),
                        sample("context", "Context", example),
                        sample("correct", "Already correct", "Please fill out the form.")
                      ),
                      draft,
                      row()
                        .style({ justify: "between" })
                        .children(caption("Or edit the sentence and check it."), check)
                    ),
                    ...(result
                      ? [
                          card()
                            .key("checked-result")
                            .style(arrival)
                            .children(
                              caption(count),
                              h.col
                                .style({ scroll: "y", maxH: 110, w: "full" })
                                .children(h.text.key("result").selectable().children(result[0]))
                            ),
                          button(
                            "continue",
                            "Set up across apps",
                            Msg.Navigate({ step: "access" }),
                            false,
                            true
                          ).style(arrival),
                        ]
                      : []),
                    caption("Only this sentence is checked. No permissions needed."),
                  ]
                : access
                  ? [
                      title("Use TinyType in other apps"),
                      caption(
                        "Allow Accessibility to correct new typing in supported Mac inputs. Autocorrect stays off until you turn it on."
                      ),
                      card().children(
                        h.text
                          .key("access-label")
                          .children(s.trusted ? "Accessibility allowed" : "Allow Accessibility"),
                        caption(
                          "When enabled, TinyType reads the focused text field as context and can replace words. Secure and unsupported fields are skipped."
                        ),
                        ...(!s.trusted
                          ? [
                              caption(
                                "Open settings, drag the TinyType tile into the list, and switch it on. Then return here."
                              ),
                            ]
                          : []),
                        button(
                          "permission",
                          s.trusted ? "Review access" : "Open Accessibility settings",
                          request(Action.Permission()),
                          !s.ready,
                          !s.trusted
                        )
                      ),
                      card().children(
                        caption(
                          s.apple_autocorrect === null
                            ? "Check macOS autocorrect to avoid two engines changing the same text."
                            : s.apple_autocorrect
                              ? "macOS autocorrect is on. Turn off Correct spelling automatically in Keyboard > Text Input > Edit to avoid conflicting corrections."
                              : "macOS autocorrect is off. Individual apps can override this setting."
                        ),
                        keyboard
                      ),
                      ...(s.trusted
                        ? [
                            button(
                              "continue",
                              "Continue",
                              Msg.Navigate({ step: "ready" }),
                              !s.ready,
                              true
                            ).style(arrival),
                          ]
                        : []),
                      button("playground-only", "Use playground only", finish),
                    ]
                  : [
                      title(
                        s.ready && s.trusted
                          ? "You're set. TinyType is paused."
                          : "Live correction isn't ready yet"
                      ),
                      caption(
                        s.ready && s.trusted
                          ? "Turn on Autocorrect while typing in TinyType when you're ready. Every launch starts paused."
                          : "You can still use the playground. Return to setup to check Accessibility and the model."
                      ),
                      card().children(
                        h.text.children("⌥⌘.   Pause or resume"),
                        h.text.children("⌥⌘Z   Undo the last correction"),
                        caption(
                          "Undo works only in the same field before further typing. The undone word is ignored until you quit."
                        ),
                        caption("Closing the window keeps TinyType in the menu bar.")
                      ),
                      button("finish", "Open TinyType", finish, false, true),
                    ])
            ),
          status,
          caption("Sentences stay on this Mac. No account needed.")
        );
    }
    const current = s.settings;
    const summary = caption(
      `${current.pause_ms} ms pause · Last ${current.word_limit} words · ${current.fixes_per_pause} fix${current.fixes_per_pause === 1 ? "" : "es"} per pause`
    );
    const adjust = button("typing-settings", m.adjusting ? "Back" : "Adjust", Msg.Adjust());
    if (m.adjusting) {
      const choices = <K extends keyof typeof current>(
        key: string,
        label: string,
        field: K,
        values: readonly (typeof current)[K][],
        format: (v: (typeof current)[K]) => string
      ) =>
        h.col.style({ gap: 8 }).children(
          h.text.children(label),
          row().children(
            ...values.map((value, i) => {
              const active = current[field] === value;
              return button(
                `${key}-${i}`,
                format(value),
                request(Action.Configure({ settings: { ...current, [field]: value } })),
                locked,
                active
              ).style({ label: `${label}: ${format(value)}${active ? ", selected" : ""}` });
            })
          )
        );
      return page
        .key("typing-preferences-page")
        .style({ scroll: "y" })
        .children(
          row().style({ justify: "between" }).children(title("Live typing settings"), adjust),
          summary,
          choices("pause", "Typing pause", "pause_ms", [250, 500, 900], (v) => `${v} ms`),
          choices(
            "words",
            "Completed words to check",
            "word_limit",
            [2, 4, 8],
            (v) => `${v} words`
          ),
          choices("fixes", "Corrections per pause", "fixes_per_pause", [1, 2, 3], (v) =>
            v === 1 ? "1 fix" : `${v} fixes`
          ),
          choices(
            "units",
            "Maximum edit span, including the tail to the caret",
            "edit_units",
            [10, 15, 20],
            (v) => `${v} units`
          ),
          choices("passive", "Underline passive voice", "passive_hints", [false, true], (v) =>
            v ? "On" : "Off"
          ),
          caption(
            "UTF-16 units. The 20-unit native ceiling cannot be raised. Multiple fixes are checked separately; Undo restores only the last one. Changing settings pauses correction and clears its undo."
          ),
          button(
            "typing-defaults",
            "Restore defaults",
            request(Action.Configure({ settings: tinytype.defaults })),
            locked
          ),
          status
        );
    }
    const description = (label: string, detail: string) =>
      h.col
        .style({ grow: 1, minW: 0, gap: 4 })
        .children(h.text.style({ weight: "semibold" }).children(label), caption(detail));
    return page
      .key("tinytype")
      .style({ scroll: "y", gap: 12, py: 16 })
      .children(
        row().children(
          h.col
            .style({ grow: 1, gap: 4 })
            .children(title("TinyType"), caption("A second look at the word you meant.")),
          button("setup-again", "Run setup again", request(Action.Setup({ open: true }))),
          button("protected-words", "Protected words", Msg.Words({ open: true }))
        ),
        card().children(
          row().children(
            description("Autocorrect while typing", "Across accessible Mac inputs. Starts paused."),
            h.kit.toggle
              .key("autocorrect")
              .style({ label: "Autocorrect while typing" })
              .prop("checked", s.enabled)
              .prop("disabled", locked || (!s.trusted && !s.enabled))
              .on("change", (on) => request(Action.Enable({ on })))
          ),
          row().children(
            description(
              s.trusted ? "Accessibility allowed" : "Accessibility permission needed",
              s.trusted
                ? "TinyType can correct text in other apps."
                : "Drag the app into System Settings with the setup guide."
            ),
            button(
              "permission",
              s.trusted ? "Open settings" : "Set up Accessibility",
              request(Action.Permission()),
              !s.ready
            )
          ),
          row().children(
            description(
              s.apple_autocorrect === null
                ? "macOS autocorrect not checked"
                : s.apple_autocorrect
                  ? "Warning: macOS autocorrect is on"
                  : "macOS autocorrect is off",
              s.apple_autocorrect
                ? "Two autocorrect engines can conflict. Turn off Correct spelling automatically."
                : "Apps can override the global setting. Spelling underlines are separate."
            ).key("apple-autocorrect"),
            keyboard
          ),
          row()
            .style({ justify: "between" })
            .children(
              h.col.style({ gap: 4 }).children(h.text.children("Live typing settings"), summary),
              adjust
            )
        ),
        card().children(
          draft,
          row()
            .style({ justify: "between" })
            .children(
              check,
              caption("English only · Careful mode"),
              button("reset", "Reset example", Msg.Draft({ text: example }))
            )
        ),
        card()
          .style({ grow: 1, minH: 138 })
          .children(
            caption(count),
            h.col.style({ scroll: "y", grow: 1, minH: 0, w: "full" }).children(
              h.text
                .key("result")
                .selectable()
                .style({ size: 16 })
                .children(result?.[0] ?? "Check a sentence to see what TinyFix would change.")
            ),
            button(
              "copy",
              "Copy corrected text",
              request(Action.Copy({ text: result?.[0] ?? "" })),
              !result
            )
          ),
        h.col
          .style({ gap: 5 })
          .children(
            status,
            caption("⌥⌘. pause / resume     ⌥⌘Z undo in the unchanged field"),
            caption(
              "Writing is never saved or sent. Preferences and protected words stay on this Mac."
            )
          )
      );
  },
});

RuneApp.run(TinyType, {});

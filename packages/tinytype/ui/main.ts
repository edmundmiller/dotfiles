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
        preview:
          action._tag === "Check" || ($.model.preview && !(action._tag === "Setup" && action.open)),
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
    const title = (text: string) => h.text.style({ size: 26, weight: "semibold" }).children(text);
    const row = () => h.row.style({ w: "full", gap: 12, align: "center" });
    const card = () =>
      h.col.style({ w: "full", gap: 12, pad: 16, radius: "lg", fill: "card", border: 1 });
    const page = h.col.style({ w: "full", h: "full", px: 32, py: 28, gap: 16, fill: "bg" });
    const request = (action: typeof Action.Type) => Msg.Send({ action });
    // The host sends errors and routine updates through the same string channel.
    const problem =
      m.error ||
      (!s.ready ||
      /^(TinyType is busy|Settings were not saved|Nothing undone|Open System Settings)/.test(
        s.status
      )
        ? s.status
        : "");
    const status = problem ? [h.text.key("status").children(problem)] : [];
    if (m.words) {
      const protect = request(Action.Protect({ word: m.word.trim() }));
      const wordError =
        problem ||
        (s.saving_words || s.word_status.startsWith("Saved on this Mac") ? "" : s.word_status);
      return page.key("words").children(
        row()
          .style({ justify: "between" })
          .children(
            title("Protected words"),
            button("words-back", "Back", Msg.Words({ open: false }))
          ),
        row()
          .style({ align: "end" })
          .children(
            h.kit.textField
              .key("protected-word-input")
              .style({ grow: 1, minW: 0 })
              .prop("placeholder", "Word")
              .prop("value", m.word)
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
        ...(wordError ? [h.text.key("word-status").children(wordError)] : []),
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
            : [h.text.children("No protected words yet")])
        ),
        ...(s.protected_words.length
          ? [
              m.confirm
                ? row().children(
                    button("cancel-clear-words", "Cancel", Msg.Confirm({ open: false })),
                    button(
                      "confirm-clear-words",
                      "Remove all saved words",
                      request(Action.Clear()),
                      locked
                    )
                  )
                : button("clear-words", "Clear saved list...", Msg.Confirm({ open: true }), locked),
            ]
          : [])
      );
    }
    const result = m.preview && s.checked === m.draft ? s.result : null;
    const draft = h.kit.textArea
      .key("draft")
      .prop("placeholder", "Sentence")
      .prop("value", m.draft)
      .prop("rows", s.setup ? 3 : 7)
      .on("change", (text) => Msg.Draft({ text }));
    const check = button(
      "check",
      s.busy ? "Checking..." : result ? "Check again" : "Check sentence",
      request(Action.Check({ text: m.draft })),
      locked || s.busy || !m.draft.trim() || m.draft.length > 16384,
      true
    );
    const arrival = { enter: "fade slide-up:8 spring:0.34", exit: "none" } as const;
    const output = result
      ? card()
          .key("checked-result")
          .style(s.setup ? arrival : {})
          .children(
            result[1] === 0
              ? h.text.children("No changes suggested")
              : h.col
                  .style({ scroll: "y", maxH: s.setup ? 110 : 180, w: "full" })
                  .children(
                    h.text.key("result").selectable().style({ size: 16 }).children(result[0])
                  ),
            ...(!s.setup
              ? [
                  button(
                    "copy",
                    result[1] ? "Copy corrected text" : "Copy text",
                    request(Action.Copy({ text: result[0] }))
                  ),
                ]
              : [])
          )
      : null;
    const keyboard = row()
      .style({ justify: "between" })
      .children(
        h.text
          .key("apple-autocorrect")
          .children(
            s.apple_autocorrect === null
              ? "macOS autocorrect unknown"
              : s.apple_autocorrect
                ? "macOS autocorrect may conflict"
                : "macOS autocorrect is off"
          ),
        button(
          "keyboard-settings",
          "Keyboard settings",
          request(Action.KeyboardSettings()),
          !s.ready
        )
      );
    const permission = button(
      "permission",
      s.trusted ? "Review access" : "Allow Accessibility",
      request(Action.Permission()),
      !s.ready,
      !s.trusted
    );
    if (s.setup) {
      const practice = m.step === "practice";
      const access = m.step === "access";
      const finish = request(Action.Setup({ open: false }));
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
          h.col
            .key(m.step)
            .style({ w: "full", grow: 1, justify: "center", gap: 18, px: 36, ...arrival })
            .children(
              row()
                .style({ justify: "between" })
                .children(
                  title(
                    practice
                      ? "Try TinyType"
                      : access
                        ? "Use TinyType in other apps"
                        : s.ready && s.trusted
                          ? "Autocorrect is paused"
                          : "Live correction isn't ready yet"
                  ),
                  ...(!practice
                    ? [
                        button(
                          "back",
                          "Back",
                          Msg.Navigate({ step: access ? "practice" : "access" })
                        ),
                      ]
                    : [])
                ),
              ...(practice
                ? [
                    card().children(
                      row().children(
                        sample("spelling", "Spelling", "I did not recieve it."),
                        sample("context", "Context", example),
                        sample("correct", "Already correct", "Please fill out the form.")
                      ),
                      draft,
                      check
                    ),
                    ...(output
                      ? [
                          output,
                          button(
                            "continue",
                            "Set up across apps",
                            Msg.Navigate({ step: "access" }),
                            false,
                            true
                          ).style(arrival),
                        ]
                      : [button("skip", "Skip example", Msg.Navigate({ step: "access" }))]),
                  ]
                : access
                  ? [
                      card().children(
                        ...(s.trusted
                          ? [
                              row()
                                .style({ justify: "between" })
                                .children(h.text.children("Accessibility allowed"), permission),
                            ]
                          : [
                              h.text.children(
                                "When autocorrect is on, TinyType reads the focused text field and can replace words."
                              ),
                              permission,
                            ]),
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
                      card().children(
                        row()
                          .style({ justify: "between" })
                          .children(h.text.children("Pause or resume"), h.text.children("⌥⌘.")),
                        row()
                          .style({ justify: "between" })
                          .children(h.text.children("Undo last correction"), h.text.children("⌥⌘Z"))
                      ),
                      button("finish", "Open TinyType", finish, false, true),
                    ])
            ),
          ...status
        );
    }
    const current = s.settings;
    const adjust = button(
      "typing-settings",
      m.adjusting ? "Back" : "Live typing settings",
      Msg.Adjust()
    );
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
          card().children(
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
              "Maximum edit span to caret (UTF-16)",
              "edit_units",
              [10, 15, 20],
              (v) => `${v} units`
            ),
            row()
              .style({ justify: "between" })
              .children(
                h.text.children("Underline passive voice"),
                h.kit.toggle
                  .key("passive")
                  .style({ label: "Underline passive voice" })
                  .prop("checked", current.passive_hints)
                  .prop("disabled", locked)
                  .on("change", (passive_hints) =>
                    request(Action.Configure({ settings: { ...current, passive_hints } }))
                  )
              )
          ),
          button(
            "typing-defaults",
            "Restore defaults",
            request(Action.Configure({ settings: tinytype.defaults })),
            locked
          ),
          ...status
        );
    }
    return page
      .key("tinytype")
      .style({ scroll: "y", gap: 12, py: 16 })
      .children(
        row().children(
          h.col.style({ grow: 1 }).children(title("TinyType")),
          button("setup-again", "Run setup again", request(Action.Setup({ open: true }))),
          button("protected-words", "Protected words", Msg.Words({ open: true }))
        ),
        card().children(
          row()
            .style({ justify: "between" })
            .children(
              h.text.children("Autocorrect while typing"),
              s.trusted || s.enabled
                ? h.kit.toggle
                    .key("autocorrect")
                    .style({ label: "Autocorrect while typing" })
                    .prop("checked", s.enabled)
                    .prop("disabled", locked)
                    .on("change", (on) => request(Action.Enable({ on })))
                : permission
            ),
          keyboard,
          row().children(adjust, ...(s.trusted ? [permission] : []))
        ),
        card().children(
          draft,
          row()
            .style({ justify: "between" })
            .children(check, button("reset", "Reset example", Msg.Draft({ text: example })))
        ),
        ...(output ? [output] : []),
        ...status
      );
  },
});

RuneApp.run(TinyType, {});

import { Command, UiSchema } from "effect/ui";
import { component, RuneShell } from "@just-be/effect-rune";
import * as Effect from "effect/Effect";
import * as Schema from "effect/Schema";
import { decodeRoamServers, RoamServerInventory } from "./roam-server.ts";

const Message = UiSchema.TaggedEnum({
  Refresh: {},
  Loaded: { inventory: RoamServerInventory },
  Failed: { message: Schema.String },
  OpenWorkspace: {},
  Opened: {},
});

const LoadServers = Command.make("roam/LoadServers", { args: {} }, () =>
  Effect.gen(function* () {
    const output = yield* RuneShell.output("pi-roam", ["list", "--json"], { timeoutMs: 10000 });
    const inventory = yield* decodeRoamServers(output);
    return Message.Loaded({ inventory });
  }).pipe(Effect.catch((error) => Effect.succeed(Message.Failed({ message: error.message }))))
);

const OpenWorkspace = Command.make("roam/OpenWorkspace", { args: {} }, () =>
  RuneShell.output("pi-roam-desktop", [], { timeoutMs: 40000 }).pipe(
    Effect.as(Message.Opened()),
    Effect.catch((error) => Effect.succeed(Message.Failed({ message: error.message })))
  )
);

const Model = Schema.Struct({
  inventory: RoamServerInventory,
  error: Schema.String,
  loaded: Schema.Boolean,
});

/** Native server dashboard; conversations intentionally remain in Roam's web UI. */
export const RoamNativeApp = component({
  name: "RoamNativeApp",
  model: Model,
  message: Message,
}).make({
  init: ($) =>
    $.set({ inventory: { v: 1, pis: [] }, error: "", loaded: false }).run(LoadServers.make({})),
  update: {
    Refresh: ($) => $.evolve({ error: "" }).run(LoadServers.make({})),
    Loaded: ($, { inventory }) => $.evolve({ inventory, loaded: true, error: "" }),
    Failed: ($, { message }) =>
      $.evolve({ inventory: { v: 1, pis: [] }, error: message, loaded: true }),
    OpenWorkspace: ($) => $.run(OpenWorkspace.make({})),
    Opened: ({ model }) => model,
  },
  view: (h, model) =>
    h.col
      .style({
        w: "full",
        h: "full",
        pad: 32,
        gap: 20,
        fill: "bg",
      })
      .children(
        h.row.style({ w: "full", gap: 12, align: "center" }).children(
          h.text.style({ size: 28, weight: "bold" }).children("Pi Roam"),
          h.spacer,
          h.kit.button
            .key("refresh")
            .prop("label", h.isRunning(LoadServers) ? "Refreshing…" : "Refresh")
            .on("press", Message.Refresh())
        ),
        h.text.style({ color: "muted" }).children("Native Effect + Rune · Meshify"),
        ...model.inventory.pis.map((server) =>
          h.col
            .key(`server-${server.name}`)
            .style({
              w: "full",
              gap: 8,
              pad: 20,
              radius: 12,
              fill: "card",
            })
            .children(
              h.text.style({ size: 20, weight: "bold" }).children(server.name),
              h.text
                .key(`state-${server.name}`)
                .children(
                  server.state === "running"
                    ? `Running on localhost:${server.port ?? "unknown"}`
                    : server.state
                )
            )
        ),
        ...(model.loaded && !model.error && model.inventory.pis.length === 0
          ? [
              h.text.children(
                "No local Pi servers found. Open the workspace to start the default server."
              ),
            ]
          : []),
        ...(model.error ? [h.text.key("error").children(model.error)] : []),
        h.kit.button
          .key("open-workspace")
          .prop("label", "Open workspace")
          .prop("variant", "submit")
          .on("press", Message.OpenWorkspace()),
        h.spacer,
        h.text
          .style({ color: "muted", size: 13 })
          .children(
            "Native preview: server status and workspace launcher. Chat opens in Roam’s web UI."
          )
      ),
});

import * as Effect from "effect/Effect";
import * as Schema from "effect/Schema";

/** The local CLI's versioned inventory; no owner links or credentials are requested. */
export const RoamServerInventory = Schema.Struct({
  v: Schema.Literal(1),
  pis: Schema.Array(
    Schema.Struct({
      name: Schema.String,
      state: Schema.String,
      port: Schema.optionalKey(Schema.Number),
    })
  ),
});

export interface RoamServerInventory extends Schema.Schema.Type<typeof RoamServerInventory> {}

/** Decode the CLI boundary before displaying server state. */
export const decodeRoamServers = Effect.fn("RoamServer.decodeInventory")(function* (json: string) {
  return yield* Schema.decodeUnknownEffect(Schema.fromJsonString(RoamServerInventory))(json);
});

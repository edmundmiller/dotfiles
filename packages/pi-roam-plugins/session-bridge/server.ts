// The session bridge on the server: four `ServerCommands` that let the owner's local programs (a Pi agent in a Rex
// terminal, a script) drive this Pi's sessions over the data directory's socket, the channel `pi-roam` itself uses.
// Only processes of the owner's OS user reach that socket (its directory is private), so, as the owner link does, the
// bridge trusts them as the owner: a message it sends is the owner's, by name. It opens no network port.
//
// - `session-bridge-list` `{ limit?, project? }`: the live sessions, the newest activity first, each with its name, its
//   project and its attention (`working`, `needs-you`, `failed`, `none`). Reads no session's worker.
// - `session-bridge-read` `{ session, entries? }`: whether its main conversation works now and its newest final answers
//   (`SessionControl.answer`); starts its worker when down.
// - `session-bridge-send` `{ session, text, steer?, requestId? }`: places `text` in its main conversation as the owner's
//   message (`whenBusy`: follow-up, or steer). A retry with the same `requestId` is placed once.
// - `session-bridge-stop` `{ session }`: a Stop of its run, if one runs.

import {
  bool,
  type Context,
  type Ctx,
  checkValue,
  contribute,
  defineFacet,
  type FacetHost,
  int,
  invalid,
  type JsonValue,
  obj,
  opt,
  PI_WORKSPACE,
  type PiRoamPrincipal,
  type Schema,
  SelectionList,
  type SelectionRow,
  SessionId,
  type Static,
  sessionOf,
  str,
  type WorkspaceId,
} from "@earendil-works/pi-roam/v1";
import { Project } from "@earendil-works/pi-roam/v1/coding";
import {
  People,
  ServerCommands,
  ServerRuntime,
  serveSelections,
  Things,
} from "@earendil-works/pi-roam/v1/server";
import {
  ANSWER_ENTRIES_MAX,
  SessionControl,
  SessionWorkspace,
} from "@earendil-works/pi-roam/v1/sessions";
import { sessionBridgePlugin } from "./plugin.ts";

/** Every live session in the Pi, the newest activity first. */
const AllSessions = sessionBridgePlugin.selection("all-sessions", {
  kinds: [SessionWorkspace],
  depth: "everything",
  sort: [{ by: "touchedAt", dir: "desc" }],
});

/** Every project in the Pi, to name a session's project. */
const AllProjects = sessionBridgePlugin.selection("all-projects", {
  kinds: [Project],
  depth: "everything",
  sort: [],
});

/** The most sessions `list` answers, and its default. */
const LIST_MAX = 200;
const LIST_DEFAULT = 30;

/** The most characters a sent message may have. */
const TEXT_MAX = 100_000;

/** A listed session, as the commands answer it. */
type Listed = {
  readonly session: SessionId;
  readonly name: string;
  readonly project: string | null;
  readonly projectId: WorkspaceId;
  readonly touchedAt: number;
  readonly attention: SelectionRow["attention"];
};

export default defineFacet((host) => {
  serveSelections(host, [AllSessions, AllProjects]);
  serveCommands(host);
});

function serveCommands(host: FacetHost<PiRoamPrincipal>): void {
  contribute(host, sessionBridgePlugin.id("list"), (self) => {
    const runtime = self.registry(ServerRuntime);
    self.contribute(ServerCommands, {
      name: "session-bridge-list",
      run: async (context, args) => {
        const { limit = LIST_DEFAULT, project } = parsed(ListArgs, "session-bridge-list", args);
        return runtime.value.host.root(async (root) => {
          const projects = new Map(
            (await rowsOf({ root, selection: AllProjects.name, screen: "projects", context })).map(
              (row) => [row.row, row.name]
            )
          );
          const wanted = project?.toLowerCase();
          const rows = await rowsOf({
            root,
            selection: AllSessions.name,
            screen: "sessions",
            context,
          });
          const sessions: Listed[] = [];
          for (const row of rows) {
            const projectName = projects.get(row.parent) ?? null;
            if (
              wanted !== undefined &&
              !(projectName ?? "").toLowerCase().includes(wanted) &&
              row.parent !== project
            )
              continue;
            sessions.push({
              // SAFETY: a Selection of a workspace kind lists lines, each row's key its workspace's id.
              session: sessionOf(row.row as WorkspaceId),
              name: row.name,
              project: projectName,
              projectId: row.parent,
              touchedAt: row.touchedAt,
              attention: row.attention,
            });
            if (sessions.length === limit) break;
          }
          return { sessions };
        }, context);
      },
    });
  });
  contribute(host, sessionBridgePlugin.id("read"), (self) => {
    const runtime = self.registry(ServerRuntime);
    const things = self.get(Things, {});
    self.contribute(ServerCommands, {
      name: "session-bridge-read",
      run: async (context, args) => {
        const { session, entries = 20 } = parsed(ReadArgs, "session-bridge-read", args);
        await live(things, session, context);
        return runtime.value.host.root(async (root) => {
          const control = await root.get(SessionControl, { session });
          return control.answer({ entries }, root);
        }, context);
      },
    });
  });
  contribute(host, sessionBridgePlugin.id("send"), (self) => {
    const runtime = self.registry(ServerRuntime);
    const things = self.get(Things, {});
    const people = self.get(People, {});
    self.contribute(ServerCommands, {
      name: "session-bridge-send",
      run: async (context, args) => {
        const {
          session,
          text,
          steer = false,
          requestId,
        } = parsed(SendArgs, "session-bridge-send", args);
        if (text.trim() === "") throw invalid("args", "session-bridge-send: `text` is blank");
        await live(things, session, context);
        const { person, name } = await people.owner({}, context);
        const request = `session-bridge:${requestId ?? crypto.randomUUID()}`;
        await runtime.value.host.root(async (root) => {
          const control = await root.get(SessionControl, { session });
          await control.send(
            {
              text,
              author: { kind: "person", person, name },
              requestId: request,
              whenBusy: steer ? "steer" : "followUp",
            },
            root
          );
        }, context);
        return { sent: true, session, requestId: request };
      },
    });
  });
  contribute(host, sessionBridgePlugin.id("stop"), (self) => {
    const runtime = self.registry(ServerRuntime);
    const things = self.get(Things, {});
    self.contribute(ServerCommands, {
      name: "session-bridge-stop",
      run: async (context, args) => {
        const { session } = parsed(SessionArgs, "session-bridge-stop", args);
        await live(things, session, context);
        return runtime.value.host.root(
          async (root) => (await root.get(SessionControl, { session })).stop({}, root),
          context
        );
      },
    });
  });
}

/** What `rowsOf` reads: a Selection of the bridge's under Pi, on a screen of its own, as `root`. */
type RowsRead = {
  readonly root: Ctx<PiRoamPrincipal>;
  readonly selection: string;
  readonly screen: string;
  readonly context: Context;
};

/** Every row of a Selection under Pi, in its order: holds its list, grows its window to the end, then lets go. */
async function rowsOf({
  root,
  selection,
  screen,
  context,
}: RowsRead): Promise<readonly SelectionRow[]> {
  const list = await root.get(SelectionList, {
    screen: sessionBridgePlugin.id(`screen-${screen}`),
    selection,
    workspace: PI_WORKSPACE,
  });
  try {
    // A list has a window only while followed.
    const followed = await list.list.watch(context);
    followed.start(async () => {});
    try {
      for (;;) {
        const { rows, moreAfter } = followed.value;
        if (!moreAfter) return rows;
        await list.more(context);
      }
    } finally {
      await followed.stop();
    }
  } finally {
    list.release();
  }
}

/** Refuses unless `session` is a live session: no id of no workspace, none archived. */
async function live(things: ArchivedOf, session: SessionId, context: Context): Promise<void> {
  const [found] = await things.archivedOf({ workspaces: [session] }, context);
  if (found === undefined) throw invalid("args", `session-bridge: no session ${session}`);
  if (found.archived) throw invalid("args", `session-bridge: session ${session} is archived`);
}

/** The part of `Things` `live` reads. */
type ArchivedOf = {
  archivedOf(
    args: { workspaces: WorkspaceId[] },
    context: Context
  ): Promise<readonly { readonly archived: boolean }[]>;
};

/** The arguments of each command, checked at the socket (a trust boundary all the same: programs make mistakes). */
const ListArgs = obj({
  limit: opt(int({ min: 1, max: LIST_MAX })),
  project: opt(str({ min: 1, max: 200 })),
});
const SessionArgs = obj({ session: SessionId });
const ReadArgs = obj({
  session: SessionId,
  entries: opt(int({ min: 1, max: ANSWER_ENTRIES_MAX })),
});
const SendArgs = obj({
  session: SessionId,
  text: str({ min: 1, max: TEXT_MAX }),
  steer: opt(bool()),
  requestId: opt(str({ min: 1, max: 150 })),
});

/** `args` checked against `schema`; an invalid error naming `command` otherwise. */
function parsed<S extends Schema<unknown>>(
  schema: S,
  command: string,
  args: JsonValue | undefined
): Static<S> {
  const value = args ?? {};
  const wrong = checkValue(schema, value);
  if (wrong !== undefined) throw invalid("args", `${command}: ${wrong}`);
  // SAFETY: checked against `schema` just now.
  return value as Static<S>;
}

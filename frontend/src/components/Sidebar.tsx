import { AnimatePresence, motion } from "motion/react";

import { groupChatsByAge } from "../chatGroups";
import { plural } from "../format";
import type { ChatSummary, TableSchema } from "../types";
import { Mark } from "./Mark";
import { SidebarItem } from "./SidebarItem";
import { ThemeToggle } from "./ThemeToggle";
import { PlusIcon } from "./icons";

interface SidebarProps {
  /** Only matters on narrow screens, where the sidebar slides over the chat. */
  open: boolean;
  chats: ChatSummary[];
  chatsError?: string;
  activeChatId: string | null;
  tables: TableSchema[];
  onNewChat: () => void;
  onOpenChat: (id: string) => void;
  onDeleteChat: (id: string) => Promise<void>;
  onAddFiles: () => void;
  onOpenTable: (name: string) => void;
  onRemoveTable: (name: string) => Promise<void>;
}

export function Sidebar(props: SidebarProps) {
  const { chats, tables } = props;

  return (
    <aside className="sidebar" id="sidebar" data-open={props.open || undefined}>
      <header className="sidebar-header">
        <Mark />
        <span className="wordmark">Text-to-SQL</span>
        <ThemeToggle />
      </header>

      <button type="button" className="new-chat" onClick={props.onNewChat}>
        <PlusIcon />
        New chat
      </button>

      <motion.nav className="sidebar-chats" aria-label="Chats" layoutScroll>
        {props.chatsError && (
          <p className="sidebar-note" role="alert">
            {props.chatsError}
          </p>
        )}
        {chats.length === 0 && !props.chatsError && (
          <p className="sidebar-note">Your chats will be kept here.</p>
        )}
        {groupChatsByAge(chats).map((group) => (
          <section key={group.label} className="sidebar-group">
            <h2 className="sidebar-title">{group.label}</h2>
            <ul className="item-list">
              <AnimatePresence initial={false}>
                {group.chats.map((chat) => (
                  <SidebarItem
                    key={chat.id}
                    title={chat.title}
                    selected={chat.id === props.activeChatId}
                    removeVerb="Delete"
                    removeQuestion="Delete this chat?"
                    onSelect={() => props.onOpenChat(chat.id)}
                    onRemove={() => props.onDeleteChat(chat.id)}
                  />
                ))}
              </AnimatePresence>
            </ul>
          </section>
        ))}
      </motion.nav>

      <section className="sidebar-data" aria-labelledby="data-title">
        <header className="sidebar-data-header">
          <h2 id="data-title" className="sidebar-title">
            Your data
          </h2>
          <button type="button" className="small-button quiet" onClick={props.onAddFiles}>
            Add files
          </button>
        </header>
        {tables.length === 0 ? (
          <p className="sidebar-note">No tables yet.</p>
        ) : (
          <ul className="item-list" aria-label="Your tables">
            <AnimatePresence initial={false}>
              {tables.map((table) => (
                <SidebarItem
                  key={table.name}
                  mono
                  title={table.name}
                  meta={plural(table.row_count, "row")}
                  removeVerb="Remove"
                  removeQuestion="Remove this table?"
                  onSelect={() => props.onOpenTable(table.name)}
                  onRemove={() => props.onRemoveTable(table.name)}
                />
              ))}
            </AnimatePresence>
          </ul>
        )}
      </section>
    </aside>
  );
}

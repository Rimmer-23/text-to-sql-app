import { AnimatePresence, MotionConfig, motion } from "motion/react";
import { useCallback, useRef, useState } from "react";

import { Composer } from "./components/Composer";
import { DropOverlay } from "./components/DropOverlay";
import { Dropzone } from "./components/Dropzone";
import { Greeting } from "./components/Greeting";
import { Mark } from "./components/Mark";
import { SampleDataButton } from "./components/SampleDataButton";
import { Sidebar } from "./components/Sidebar";
import { Suggestions } from "./components/Suggestions";
import { TableDialog } from "./components/TableDialog";
import { Thread } from "./components/Thread";
import { UploadNotice } from "./components/UploadNotice";
import { MenuIcon, PlusIcon } from "./components/icons";
import { useChats } from "./hooks/useChats";
import { useFileUpload } from "./hooks/useFileUpload";
import { useWorkspace } from "./hooks/useWorkspace";
import { SPRING } from "./motion";
import { suggestQuestions } from "./suggestions";

export function App() {
  const workspace = useWorkspace();
  const chats = useChats(workspace.workspaceId, workspace.forget);
  const upload = useFileUpload(workspace.upload, workspace.createSampleData);
  const { add: addFiles } = upload;
  const [previewName, setPreviewName] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const questionInput = useRef<HTMLTextAreaElement>(null);

  const { tables } = workspace;
  const loading = workspace.loading || chats.loading;
  const loadError = workspace.loadError ?? chats.loadError;
  // A new chat centers the question box; it glides down once there is something to show.
  const isNewChat = !loading && !loadError && chats.turns.length === 0;
  const needsData = isNewChat && tables.length === 0;

  const chooseFiles = useCallback(() => fileInput.current?.click(), []);
  const closePreview = useCallback(() => setPreviewName(null), []);

  function openChat(id: string | null) {
    chats.open(id);
    setSidebarOpen(false);
    // Not on touch screens, where it would bring up the keyboard over the chat.
    if (window.matchMedia?.("(pointer: fine)").matches) questionInput.current?.focus();
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="app">
        <Sidebar
          open={sidebarOpen}
          chats={chats.chats}
          chatsError={chats.listError}
          activeChatId={chats.activeId}
          tables={tables}
          onNewChat={() => openChat(null)}
          onOpenChat={openChat}
          onDeleteChat={chats.remove}
          onAddFiles={chooseFiles}
          onOpenTable={setPreviewName}
          onRemoveTable={workspace.removeTable}
        />
        <div className="scrim" onClick={() => setSidebarOpen(false)} />

        <main className="chat" data-new={isNewChat || undefined}>
          <header className="chat-bar">
            <button
              type="button"
              className="icon-button"
              aria-label="Chats and data"
              aria-expanded={sidebarOpen}
              aria-controls="sidebar"
              onClick={() => setSidebarOpen(!sidebarOpen)}
            >
              <MenuIcon />
            </button>
            <button
              type="button"
              className="icon-button"
              aria-label="Start a new chat"
              onClick={() => openChat(null)}
            >
              <PlusIcon />
            </button>
          </header>

          {loading ? (
            <p className="chat-loading" aria-live="polite">
              <Mark state="thinking" />
              {workspace.loading ? "Loading your data…" : "Opening the chat…"}
            </p>
          ) : loadError ? (
            <div className="load-error" role="alert">
              <p className="load-error-title">Your data didn't load</p>
              <p>{loadError}</p>
              <button type="button" className="button" onClick={() => window.location.reload()}>
                Try again
              </button>
            </div>
          ) : (
            <AnimatePresence mode="popLayout">
              {isNewChat ? (
                <Greeting
                  key={needsData ? "upload" : "ask"}
                  title={
                    needsData ? "Upload your data to get started" : "What do you want to know?"
                  }
                  text={
                    needsData
                      ? "Each file or Excel sheet becomes a table. Then ask about them in plain English."
                      : undefined
                  }
                />
              ) : (
                <Thread key={chats.activeId} turns={chats.turns} onAsk={chats.ask} />
              )}
            </AnimatePresence>
          )}

          <motion.div
            className="dock"
            layout="position"
            layoutDependency={isNewChat}
            transition={SPRING}
          >
            <UploadNotice state={upload.state} />
            {needsData ? (
              <Dropzone
                busy={upload.busy}
                onChoose={chooseFiles}
                onCreateSample={() => void upload.invent()}
              />
            ) : (
              <Composer
                inputRef={questionInput}
                placeholder={
                  tables.length === 0
                    ? "Add a file to ask questions"
                    : isNewChat
                      ? "Ask about your data"
                      : "Ask a follow-up question"
                }
                disabled={tables.length === 0}
                busy={loading || chats.turns.at(-1)?.status === "pending"}
                onAsk={(question) => void chats.ask(question)}
                onAddFiles={chooseFiles}
              />
            )}
            {isNewChat && !needsData && (
              <>
                <Suggestions
                  questions={suggestQuestions(tables)}
                  onAsk={(question) => void chats.ask(question)}
                />
                <SampleDataButton
                  className="text-button sample-again"
                  busy={upload.busy}
                  onCreate={() => void upload.invent()}
                />
              </>
            )}
          </motion.div>
        </main>

        <input
          ref={fileInput}
          type="file"
          accept=".csv,.xlsx,.xls"
          multiple
          hidden
          data-testid="file-input"
          onChange={(event) => {
            // Copied by `addFiles` before the input is reset, which allows the same file again.
            void addFiles(event.target.files);
            event.target.value = "";
          }}
        />
        <TableDialog
          table={tables.find((table) => table.name === previewName) ?? null}
          onClose={closePreview}
        />
        <DropOverlay onDrop={addFiles} />
      </div>
    </MotionConfig>
  );
}

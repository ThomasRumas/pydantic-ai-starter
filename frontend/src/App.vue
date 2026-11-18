<script setup lang="ts">
import { ScrollText, Settings, Sparkles, Trash2 } from '@lucide/vue'
import { storeToRefs } from 'pinia'
import { computed, ref } from 'vue'
import { toast } from 'vue-sonner'
import AdministrationView from './components/administration/AdministrationView.vue'
import ChatHeader from './components/chat/ChatHeader.vue'
import ChatPanel from './components/chat/ChatPanel.vue'
import LogsView from './components/logs/LogsView.vue'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from './components/ui/alert-dialog'
import { Toaster } from './components/ui/sonner'
import { Card } from './components/ui/card'
import { Separator } from './components/ui/separator'
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarTrigger,
} from './components/ui/sidebar'
import { useSessionStore } from './stores/session/session.ts'
import { useAgentPreferencesStore } from './stores/agent-preferences/agent-preferences.ts'

const store = useSessionStore()
const agentPreferences = useAgentPreferencesStore()
// Prefetched so chat requests carry saved agent model selections before the page is opened.
void agentPreferences.load()
if (!store.activeSession)
  void store.getSessions().then(() => {
    if (!store.activeSession) store.createSession()
  })
const { sessions, activeSession, activeSessionId } = storeToRefs(store)
// The store keeps creation order; the sidebar shows the most recent session first.
const recentSessions = computed(() => [...sessions.value].reverse())
const view = ref<'chat' | 'administration' | 'logs'>('chat')
const viewTitles = {
  chat: 'Signal console',
  administration: 'Agent administration',
  logs: 'Backend logs',
} as const
const sessionNavigationLocked = ref(false)
function setChatBusy(value: boolean) {
  sessionNavigationLocked.value = value
}
function newSession() {
  if (!sessionNavigationLocked.value) {
    view.value = 'chat'
    store.createSession()
  }
}
function selectSession(id: string) {
  if (!sessionNavigationLocked.value) {
    view.value = 'chat'
    store.selectSession(id)
  }
}
// The sidebar only asks: the session is deleted once the user confirms in the dialog.
const pendingDeletion = ref<{ id: string; title: string } | null>(null)
const confirmingDeletion = ref(false)
function requestDeletion(id: string) {
  const session = sessions.value.find((candidate) => candidate.id === id)
  if (session && !sessionNavigationLocked.value) {
    pendingDeletion.value = { id: session.id, title: session.title }
    confirmingDeletion.value = true
  }
}
async function confirmDeletion() {
  // The dialog closes itself on action: the target outlives it, so the click can still read it.
  const target = pendingDeletion.value
  if (!target) return
  if (await store.deleteSession(target.id))
    toast.success('Session deleted', { description: target.title })
  else toast.error('The session could not be deleted from this browser')
}
</script>
<template>
  <SidebarProvider class="dark" data-theme="dark">
    <Sidebar collapsible="icon" aria-label="Agent navigation">
      <SidebarHeader class="p-3">
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg" tooltip="Signal"
              ><span
                class="flex aspect-square size-8 items-center justify-center rounded-lg bg-sidebar-primary text-sidebar-primary-foreground"
              >
                <Sparkles /> </span
              ><span class="flex flex-col gap-0.5 leading-none"
                ><span class="truncate font-semibold">Signal</span
                ><span class="truncate text-xs text-sidebar-foreground/70">Pydantic AI</span></span
              ></SidebarMenuButton
            >
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>Navigate</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton
                  :is-active="view === 'chat'"
                  aria-label="Open chat view"
                  tooltip="Chat"
                  @click="view = 'chat'"
                  ><Sparkles /><span>Chat</span></SidebarMenuButton
                >
              </SidebarMenuItem>
              <SidebarMenuItem>
                <SidebarMenuButton
                  :is-active="view === 'administration'"
                  aria-label="Open agent administration"
                  tooltip="Administration"
                  @click="view = 'administration'"
                  ><Settings /><span>Administration</span></SidebarMenuButton
                >
              </SidebarMenuItem>
              <SidebarMenuItem>
                <SidebarMenuButton
                  :is-active="view === 'logs'"
                  aria-label="Open backend logs"
                  tooltip="Logs"
                  @click="view = 'logs'"
                  ><ScrollText /><span>Logs</span></SidebarMenuButton
                >
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
        <SidebarGroup>
          <SidebarGroupLabel>Sessions</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem v-for="session in recentSessions" :key="session.id">
                <SidebarMenuButton
                  :is-active="session.id === activeSessionId"
                  :aria-label="`Select ${session.title}`"
                  :disabled="sessionNavigationLocked"
                  @click="selectSession(session.id)"
                  ><span class="truncate">{{ session.title }}</span>
                </SidebarMenuButton>
                <SidebarMenuAction
                  :aria-label="`Delete ${session.title}`"
                  :title="`Delete ${session.title}`"
                  :disabled="sessionNavigationLocked"
                  @click.stop="requestDeletion(session.id)"
                >
                  <Trash2 />
                </SidebarMenuAction>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
    </Sidebar>
    <SidebarInset>
      <header class="material flex h-12 shrink-0 items-center gap-2 border-b border-white/5 px-4">
        <SidebarTrigger aria-label="Toggle agent sidebar" />
        <Separator orientation="vertical" class="mr-1 h-5" /><span
          class="text-sm font-medium text-muted-foreground"
          >{{ viewTitles[view] }}</span
        >
      </header>
      <main class="flex min-h-0 flex-1 px-4 py-6 text-foreground sm:px-6 lg:py-10">
        <!-- Kept mounted (hidden) in the other views: a running answer must survive a look at the logs. -->
        <Card
          v-show="view === 'chat'"
          class="mx-auto flex h-[calc(100vh-8rem)] w-full min-w-0 flex-col overflow-hidden shadow-[var(--shadow-material)]"
          aria-label="AI chat console"
          data-layout-region="chat"
        >
          <ChatHeader
            :navigation-locked="sessionNavigationLocked"
            :session-title="activeSession?.title"
            @new-chat="newSession"
          />
          <ChatPanel @busy="setChatBusy" />
        </Card>
        <div
          v-if="view === 'logs'"
          class="mx-auto h-[calc(100vh-8rem)] w-full min-w-0"
          data-layout-region="logs"
        >
          <LogsView />
        </div>
        <div
          v-else-if="view === 'administration'"
          class="mx-auto h-[calc(100vh-8rem)] w-full min-w-0 overflow-y-auto"
        >
          <AdministrationView />
        </div>
      </main>
    </SidebarInset>
    <AlertDialog v-model:open="confirmingDeletion">
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Delete this session?</AlertDialogTitle>
          <AlertDialogDescription>
            "{{ pendingDeletion?.title }}" and its messages will be removed from this browser. This
            cannot be undone.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction
            class="bg-destructive text-white hover:bg-destructive/90 dark:bg-destructive/60"
            @click="confirmDeletion"
            >Delete</AlertDialogAction
          >
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
    <Toaster position="top-right" theme="dark" rich-colors />
  </SidebarProvider>
</template>

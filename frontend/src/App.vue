<script setup lang="ts">
import { Sparkles, Activity, Plus, Trash2, Wifi } from '@lucide/vue'
import { storeToRefs } from 'pinia'
import { ref, watch } from 'vue'
import ChatHeader from './components/chat/ChatHeader.vue'
import ChatPanel from './components/chat/ChatPanel.vue'
import DelegatedSpecialistAside from './components/chat/DelegatedSpecialistAside.vue'
import { Badge } from './components/ui/badge'
import { Card } from './components/ui/card'
import { Separator } from './components/ui/separator'
import type { SessionMetrics } from './components/chat/dto/chat.dto'
import type { DelegatedSpecialistPanel } from './components/chat/ChatPanel.utils'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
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

const store = useSessionStore()
const sessionMetrics = ref<SessionMetrics>({
  input_tokens: 0,
  output_tokens: 0,
  cache_read_tokens: 0,
  total_tokens: 0,
})
if (!store.activeSession)
  void store.getSessions().then(() => {
    if (!store.activeSession) store.createSession()
  })
const { sessions, activeSessionId } = storeToRefs(store)
const sessionNavigationLocked = ref(false)
const specialistPanels = ref<DelegatedSpecialistPanel[]>([])
function setChatBusy(value: boolean) {
  sessionNavigationLocked.value = value
}
function setSessionMetrics(value: typeof sessionMetrics.value) {
  sessionMetrics.value = value
}
function setSpecialistPanels(value: DelegatedSpecialistPanel[]) {
  specialistPanels.value = value
}
watch(activeSessionId, () => {
  sessionMetrics.value = {
    input_tokens: 0,
    output_tokens: 0,
    cache_read_tokens: 0,
    total_tokens: 0,
  }
})
function newSession() {
  if (!sessionNavigationLocked.value) store.createSession()
}
function selectSession(id: string) {
  if (!sessionNavigationLocked.value) store.selectSession(id)
}
function deleteSession(id: string) {
  if (!sessionNavigationLocked.value) void store.deleteSession(id)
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
          <SidebarGroupLabel>Agents</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton :is-active="true" tooltip="Signal" aria-label="Signal">
                  <Activity /><span>Signal</span>
                  <Badge variant="secondary" class="ml-auto group-data-[collapsible=icon]:hidden"
                    >Active</Badge
                  >
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
        <SidebarGroup>
          <SidebarGroupLabel>Sessions</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton
                  aria-label="Start a new chat"
                  :disabled="sessionNavigationLocked"
                  @click="newSession"
                >
                  <Plus /><span>New chat</span>
                </SidebarMenuButton>
              </SidebarMenuItem>
              <SidebarMenuItem v-for="session in sessions" :key="session.id">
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
                  @click.stop="deleteSession(session.id)"
                >
                  <Trash2 />
                </SidebarMenuAction>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarFooter class="p-3">
        <Badge variant="outline" class="justify-center gap-1.5"> <Wifi /> Local agent </Badge>
      </SidebarFooter>
    </Sidebar>
    <SidebarInset>
      <header class="flex h-12 shrink-0 items-center gap-2 border-b px-4">
        <SidebarTrigger aria-label="Toggle agent sidebar" />
        <Separator orientation="vertical" class="mr-1 h-5" /><span
          class="text-sm font-medium text-muted-foreground"
          >Signal console</span
        >
      </header>
      <main class="flex min-h-0 flex-1 px-4 py-6 text-foreground sm:px-6 lg:py-10">
        <div
          class="mx-auto grid w-full min-w-0 gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(18rem,24rem)]"
          data-layout="chat-with-specialist-aside"
        >
          <Card
            class="flex min-h-[calc(100vh-8rem)] min-w-0 flex-col overflow-hidden lg:min-h-[calc(100vh-10rem)]"
            aria-label="AI chat console"
            data-layout-region="chat"
          >
            <ChatHeader
              :metrics="sessionMetrics"
              :navigation-locked="sessionNavigationLocked"
              @new-chat="newSession"
            />
            <ChatPanel
              @busy="setChatBusy"
              @metrics="setSessionMetrics"
              @specialist-panels="setSpecialistPanels"
            />
          </Card>
          <DelegatedSpecialistAside :panels="specialistPanels" />
        </div>
      </main>
    </SidebarInset>
  </SidebarProvider>
</template>

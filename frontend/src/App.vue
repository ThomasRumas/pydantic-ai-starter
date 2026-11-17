<script setup lang="ts">
import { Sparkles, Trash2 } from '@lucide/vue'
import { storeToRefs } from 'pinia'
import { ref } from 'vue'
import ChatHeader from './components/chat/ChatHeader.vue'
import ChatPanel from './components/chat/ChatPanel.vue'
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

const store = useSessionStore()
if (!store.activeSession)
  void store.getSessions().then(() => {
    if (!store.activeSession) store.createSession()
  })
const { sessions, activeSessionId } = storeToRefs(store)
const sessionNavigationLocked = ref(false)
function setChatBusy(value: boolean) {
  sessionNavigationLocked.value = value
}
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
          <SidebarGroupLabel>Sessions</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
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
    </Sidebar>
    <SidebarInset>
      <header class="material flex h-12 shrink-0 items-center gap-2 border-b border-white/5 px-4">
        <SidebarTrigger aria-label="Toggle agent sidebar" />
        <Separator orientation="vertical" class="mr-1 h-5" /><span
          class="text-sm font-medium text-muted-foreground"
          >Signal console</span
        >
      </header>
      <main class="flex min-h-0 flex-1 px-4 py-6 text-foreground sm:px-6 lg:py-10">
        <Card
          class="mx-auto flex h-[calc(100vh-8rem)] w-full min-w-0 flex-col overflow-hidden shadow-[var(--shadow-material)]"
          aria-label="AI chat console"
          data-layout-region="chat"
        >
          <ChatHeader :navigation-locked="sessionNavigationLocked" @new-chat="newSession" />
          <ChatPanel @busy="setChatBusy" />
        </Card>
      </main>
    </SidebarInset>
  </SidebarProvider>
</template>

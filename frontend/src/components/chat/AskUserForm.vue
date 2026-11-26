<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Button } from '../ui/button'
import { FieldGroup, FieldLabel, FieldLegend, FieldSet } from '../ui/field'
import { RadioGroup, RadioGroupItem } from '../ui/radio-group'
import { formatAnswers, selectedAnswers, type AskUserForm } from './dto/tool-results.dto'

const props = defineProps<{
  form: AskUserForm
  /** The user message that answered this batch, when there is one: the form is then read-only. */
  answer?: string
  disabled?: boolean
}>()
const emit = defineEmits<{ submit: [message: string] }>()

const picked = ref<(string | null)[]>(props.form.questions.map(() => null))
const step = ref(0)
const answers = computed(() =>
  props.answer ? selectedAnswers(props.form, props.answer) : picked.value,
)
const locked = computed(() => props.answer !== undefined || props.disabled === true)
const complete = computed(() => answers.value.every((answer) => answer !== null))

const current = computed(() => props.form.questions[step.value])

const questionStep = ref<HTMLElement | null>(null)
watch(step, () => questionStep.value?.focus(), { flush: 'post' })

function pick(option: string) {
  picked.value[step.value] = option
  next()
}
function prev() {
  if (step.value > 0) step.value -= 1
}
function next() {
  if (step.value < props.form.questions.length - 1) step.value += 1
}

function submit() {
  if (!locked.value && complete.value) emit('submit', formatAnswers(props.form, picked.value))
}
</script>

<template>
  <section class="flex flex-col gap-3" data-testid="ask-user-form" :aria-label="form.title">
    <h2 class="text-lg font-semibold">{{ form.title }}</h2>
    <p v-if="form.intro" class="text-muted-foreground">{{ form.intro }}</p>
    <form class="flex flex-col gap-5" @submit.prevent="submit">
      <!-- read-only history: every question at once, scannable -->
      <FieldGroup v-if="answer !== undefined">
        <FieldSet
          v-for="(question, index) in form.questions"
          :key="index"
          class="min-w-0"
          :disabled="locked"
        >
          <FieldLegend class="font-semibold">{{ index + 1 }}. {{ question.question }}</FieldLegend>
          <RadioGroup
            :model-value="answers[index] ?? undefined"
            :disabled="locked"
            :aria-label="question.question"
            class="flex flex-col items-start"
          >
            <FieldLabel
              v-for="option in question.options"
              :key="option"
              class="w-full cursor-default rounded-md border border-input p-3 font-normal"
            >
              <RadioGroupItem :value="option" />
              <span class="min-w-0 break-words">{{ option }}</span>
            </FieldLabel>
          </RadioGroup>
        </FieldSet>
      </FieldGroup>
      <!-- live: one question at a time -->
      <!-- min-w-0 on the fieldset and on the option text: a long unbreakable option inflates
           their automatic min-width and would push the whole form out of the message card -->
      <template v-else>
        <div
          ref="questionStep"
          class="flex flex-col gap-3 focus:outline-none"
          tabindex="-1"
          data-testid="ask-user-step"
        >
          <p
            v-if="form.questions.length > 1"
            class="text-sm text-muted-foreground"
            role="status"
            aria-live="polite"
          >
            Question {{ step + 1 }} of {{ form.questions.length }}
          </p>
          <FieldGroup>
            <FieldSet class="min-w-0" :disabled="locked">
              <FieldLegend class="font-semibold">{{ step + 1 }}. {{ current?.question }}</FieldLegend>
              <RadioGroup
                :model-value="picked[step] ?? undefined"
                :disabled="locked"
                :aria-label="current?.question"
                class="flex flex-col items-start"
                @update:model-value="(value) => pick(String(value))"
              >
                <FieldLabel
                  v-for="option in current?.options"
                  :key="option"
                  class="w-full cursor-pointer rounded-md border border-input p-3 font-normal"
                  :class="locked ? 'cursor-default' : ''"
                >
                  <RadioGroupItem :value="option" />
                  <span class="min-w-0 break-words">{{ option }}</span>
                </FieldLabel>
              </RadioGroup>
            </FieldSet>
          </FieldGroup>
        </div>
        <div v-if="form.questions.length > 1" class="flex items-center justify-between gap-2">
          <Button
            type="button"
            variant="outline"
            data-testid="ask-user-back"
            :disabled="step === 0"
            @click="prev"
          >
            Back
          </Button>
          <Button
            v-if="step < form.questions.length - 1"
            type="button"
            variant="outline"
            data-testid="ask-user-next"
            @click="next"
          >
            Next
          </Button>
        </div>
      </template>
      <Button
        v-if="answer === undefined"
        type="submit"
        class="w-full rounded-full bg-foreground text-background hover:bg-foreground/90"
        :disabled="locked || !complete"
      >
        {{ form.submit_label || 'Submit' }}
      </Button>
    </form>
  </section>
</template>

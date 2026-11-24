<script setup lang="ts">
import { computed, ref } from 'vue'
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
const answers = computed(() =>
  props.answer ? selectedAnswers(props.form, props.answer) : picked.value,
)
const locked = computed(() => props.answer !== undefined || props.disabled === true)
const complete = computed(() => answers.value.every((answer) => answer !== null))

function submit() {
  if (!locked.value && complete.value) emit('submit', formatAnswers(props.form, picked.value))
}
</script>

<template>
  <section class="flex flex-col gap-3" data-testid="ask-user-form" :aria-label="form.title">
    <h2 class="text-lg font-semibold">{{ form.title }}</h2>
    <p v-if="form.intro" class="text-muted-foreground">{{ form.intro }}</p>
    <form class="flex flex-col gap-5" @submit.prevent="submit">
      <FieldGroup>
        <!-- min-w-0 on the fieldset and on the option text: a long unbreakable option inflates
             their automatic min-width and would push the whole form out of the message card -->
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
            @update:model-value="(value) => (picked[index] = String(value))"
          >
            <FieldLabel
              v-for="option in question.options"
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

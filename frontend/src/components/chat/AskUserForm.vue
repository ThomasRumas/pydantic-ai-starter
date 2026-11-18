<script setup lang="ts">
import { computed, ref } from 'vue'
import { Button } from '../ui/button'
import { Card } from '../ui/card'
import { RadioGroup, RadioGroupItem } from '../ui/radio-group'
import { Separator } from '../ui/separator'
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
    <Card class="gap-0 rounded-xl p-5">
      <form class="flex flex-col gap-5" @submit.prevent="submit">
        <template v-for="(question, index) in form.questions" :key="index">
          <Separator v-if="index > 0" />
          <fieldset class="flex flex-col gap-3" :disabled="locked">
            <legend class="mb-3 font-semibold">{{ index + 1 }}. {{ question.question }}</legend>
            <RadioGroup
              :model-value="answers[index] ?? undefined"
              :disabled="locked"
              :aria-label="question.question"
              @update:model-value="(value) => (picked[index] = String(value))"
            >
              <label
                v-for="option in question.options"
                :key="option"
                class="flex cursor-pointer items-center gap-3"
                :class="locked ? 'cursor-default' : ''"
              >
                <RadioGroupItem :value="option" />
                <span>{{ option }}</span>
              </label>
            </RadioGroup>
          </fieldset>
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
    </Card>
  </section>
</template>

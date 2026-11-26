import { z } from 'zod'

const askUserSchema = z.object({
  title: z.string().min(1),
  intro: z.string().optional(),
  submit_label: z.string().optional(),
  questions: z
    .array(z.object({ question: z.string().min(1), options: z.array(z.string().min(1)).min(2) }))
    .min(1),
})

const httpUrl = z.string().refine((value) => /^https?:\/\//i.test(value))

const offerSchema = z.object({
  rank: z.number().int().positive(),
  name: z.string().min(1),
  merchant: z.string(),
  price: z.number().positive(),
  currency: z.string().min(1),
  availability: z.enum(['in_stock', 'out_of_stock', 'preorder', 'unknown']),
  url: httpUrl,
  image: z.string(),
  badge: z.enum(['best_value', 'lowest_price']).nullable(),
  highlights: z.array(z.string()),
  rating: z
    .object({ value: z.number(), best: z.number(), count: z.number().nullable() })
    .nullable(),
})

const shoppingSchema = z.object({
  kind: z.literal('shopping'),
  query: z.string(),
  budget: z.number().nullable(),
  recommendations: z.array(offerSchema),
  cheapest_over_budget: offerSchema.nullable(),
  issues: z.array(z.object({ merchant: z.string(), reason: z.string() })),
})

const webResearchSchema = z.object({
  kind: z.literal('web_research'),
  status: z.enum(['ok', 'no_results', 'search_unavailable']),
  answer: z.string(),
  sources: z.array(z.object({ number: z.number().int(), title: z.string(), url: httpUrl })),
  detail: z.string().nullable(),
})

const travelSchema = z.object({
  kind: z.literal('travel'),
  status: z.enum(['ok', 'unavailable']),
  answer: z.string(),
  detail: z.string().nullable(),
})

export type AskUserForm = z.infer<typeof askUserSchema>
export type ShoppingOffer = z.infer<typeof offerSchema>
export type ShoppingResult = z.infer<typeof shoppingSchema>
export type WebResearchResult = z.infer<typeof webResearchSchema>
export type TravelResult = z.infer<typeof travelSchema>

function parseWith<T>(schema: z.ZodType<T>, value: unknown): T | null {
  const parsed = schema.safeParse(value)
  return parsed.success ? parsed.data : null
}

/** The form the `ask_user_questions` tool returned: the backend writes it, the browser renders it. */
const askUserResultSchema = askUserSchema.extend({ kind: z.literal('ask_user_questions') })

export const parseAskUser = (output: unknown) => parseWith(askUserResultSchema, output)
export const parseShopping = (output: unknown) => parseWith(shoppingSchema, output)
export const parseWebResearch = (output: unknown) => parseWith(webResearchSchema, output)
export const parseTravel = (output: unknown) => parseWith(travelSchema, output)

/** The user's answers as one readable message: `1. Question: Option` per line. */
export function formatAnswers(form: AskUserForm, answers: readonly (string | null)[]): string {
  return form.questions.map((q, i) => `${i + 1}. ${q.question}: ${answers[i] ?? ''}`).join('\n')
}

/** The options a user message already chose, read back from `formatAnswers` output. */
export function selectedAnswers(form: AskUserForm, message: string): (string | null)[] {
  const lines = new Set(message.split('\n'))
  return form.questions.map(
    (q, i) => q.options.find((option) => lines.has(`${i + 1}. ${q.question}: ${option}`)) ?? null,
  )
}

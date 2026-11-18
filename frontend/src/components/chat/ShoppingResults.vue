<script setup lang="ts">
import { Badge } from '../ui/badge'
import type { ShoppingOffer, ShoppingResult } from './dto/tool-results.dto'

defineProps<{ result: ShoppingResult }>()

const badgeLabels = { best_value: 'Best value', lowest_price: 'Lowest price' } as const

function formatPrice(offer: ShoppingOffer): string {
  return new Intl.NumberFormat(undefined, { style: 'currency', currency: offer.currency }).format(
    offer.price,
  )
}

function ratingLabel(offer: ShoppingOffer): string | null {
  const { rating } = offer
  if (!rating) return null
  const count = rating.count ? ` (${rating.count} reviews)` : ''
  return `Rated ${rating.value}/${rating.best}${count}`
}

function bullets(offer: ShoppingOffer): string[] {
  const rating = ratingLabel(offer)
  return [...offer.highlights, ...(rating ? [rating] : [])]
}
</script>

<template>
  <section class="flex flex-col gap-4" data-testid="shopping-results" aria-label="Recommendations">
    <h2 v-if="result.recommendations.length" class="text-lg font-semibold">
      {{ result.recommendations.length }} recommendation{{
        result.recommendations.length > 1 ? 's' : ''
      }}
    </h2>
    <p v-else class="text-muted-foreground" role="status">
      No offer found<template v-if="result.cheapest_over_budget">
        within budget. The cheapest is
        <a
          :href="result.cheapest_over_budget.url"
          target="_blank"
          rel="noopener noreferrer"
          class="underline"
          >{{ result.cheapest_over_budget.name }}</a
        >
        at {{ formatPrice(result.cheapest_over_budget) }}.</template
      ><template v-else>.</template>
    </p>
    <ol class="flex flex-col divide-y divide-border">
      <li
        v-for="offer in result.recommendations"
        :key="offer.url"
        class="flex gap-4 py-5 first:pt-0"
        data-testid="shopping-offer"
      >
        <img
          v-if="offer.image"
          :src="offer.image"
          :alt="offer.name"
          loading="lazy"
          referrerpolicy="no-referrer"
          class="size-28 shrink-0 rounded-lg bg-white object-contain"
        />
        <div v-else class="size-28 shrink-0 rounded-lg bg-muted" aria-hidden="true" />
        <div class="flex min-w-0 flex-col gap-1.5">
          <a
            :href="offer.url"
            target="_blank"
            rel="noopener noreferrer"
            class="font-semibold hover:underline"
            >{{ offer.rank }}. {{ offer.name }}</a
          >
          <Badge
            v-if="offer.badge"
            variant="secondary"
            class="w-fit bg-emerald-500/15 font-normal text-emerald-400"
            >{{ badgeLabels[offer.badge] }}</Badge
          >
          <p
            class="text-2xl font-semibold"
            :class="offer.badge === 'best_value' ? 'text-emerald-400' : ''"
          >
            {{ formatPrice(offer) }}
          </p>
          <ul v-if="bullets(offer).length" class="list-disc pl-5 marker:text-muted-foreground">
            <li v-for="bullet in bullets(offer)" :key="bullet">{{ bullet }}</li>
          </ul>
          <p class="text-xs text-muted-foreground">
            {{ offer.merchant
            }}<template v-if="offer.availability === 'out_of_stock'"> · out of stock</template>
          </p>
        </div>
      </li>
    </ol>
    <ul
      v-if="result.issues.length"
      class="text-xs text-muted-foreground"
      aria-label="Merchant issues"
    >
      <li v-for="issue in result.issues" :key="issue.merchant + issue.reason">
        {{ issue.merchant }}: {{ issue.reason }}
      </li>
    </ul>
  </section>
</template>

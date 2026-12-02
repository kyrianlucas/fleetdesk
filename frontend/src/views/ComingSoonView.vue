<script setup>
defineProps({
  title: { type: String, required: true },
  phase: { type: String, required: true },
})
</script>

<template>
  <section class="page">
    <h1>{{ title }}</h1>
    <div class="empty-state">
      <p>This page is built in phase {{ phase }} of the project.</p>
    </div>
  </section>
</template>

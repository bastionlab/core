<!-- a share link (dash-share): the page on its own, no nav, no polling, no chat -->
<script setup lang="ts">
const down = useState('share:down', () => false)
</script>

<template>
  <main class="wrap">
    <div v-if="down" class="errbox" role="alert">
      <p>{{ $t('common.shareDown') }}</p>
      <button class="btn" @click="reloadNuxtApp()">{{ $t('common.retry') }}</button>
    </div>
    <slot v-else />
  </main>
</template>

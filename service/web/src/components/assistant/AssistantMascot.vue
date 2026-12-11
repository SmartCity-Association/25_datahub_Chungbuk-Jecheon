<template><span class="assistant-mascot mdi mdi-message-text-outline" aria-hidden="true"></span></template>
<script setup>
defineProps({ variant: { type: String, default: 'flat' } })
</script>
<style>
.assistant-mascot { display: inline-flex; flex: 0 0 auto; align-items: center; justify-content: center; width: var(--assistant-mascot-size, 40px); height: var(--assistant-mascot-size, 40px); background: #e5f4f8; color: #126486; border-radius: 50%; font-size: 1.4em; }
</style>

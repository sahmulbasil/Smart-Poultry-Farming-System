<template>

  <div class="cam-page">

    <button
      @click="toggleStream"
      :class="[
        'cam-btn',
        { active: isStreaming }
      ]"
    >

      {{
        isStreaming
        ? 'Stop Camera'
        : 'Start Camera'
      }}

    </button>

    <div
      v-if="isStreaming"
      class="stream-box"
    >

      <img
        :src="streamUrl"
        class="camera-stream"
      />

    </div>

    <div
      :class="
        app.detection_status === 'NORMAL'
          ? 'status-normal'
          : 'status-abnormal'
      "
    >

      {{
        app.detection_status === 'NORMAL'
          ? '🟢 NORMAL'
          : '🔴 ABNORMAL'
      }}

    </div>

  </div>

</template>

<script setup>

import '../assets/css/cam.css'

import {
  ref,
  onMounted
} from 'vue'

import { useAppStore } from '../stores/app'

const app = useAppStore()

const isStreaming = ref(false)

const streamUrl = ref('')

onMounted(() => {

  const savedCamera =
    localStorage.getItem(
      'camera_active'
    )

  isStreaming.value =
    savedCamera === 'true'

  if (isStreaming.value) {

    streamUrl.value = '/stream'
  }
})

function toggleStream() {

  isStreaming.value =
    !isStreaming.value

  localStorage.setItem(
    'camera_active',
    isStreaming.value
  )

  if (isStreaming.value) {

    streamUrl.value = '/stream'

  } else {

    streamUrl.value = ''
  }
}

</script>
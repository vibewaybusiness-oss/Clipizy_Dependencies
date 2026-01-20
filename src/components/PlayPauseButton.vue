<template>
  <button
    :class="['play-pause-button', { playing: isPlaying }, size]"
    @click="handleClick"
    :aria-label="isPlaying ? 'Pause' : 'Play'"
    type="button"
  >
    <div class="icon-container">
      <div class="play-icon">
        <svg viewBox="0 0 24 24" fill="currentColor" xmlns="http://www.w3.org/2000/svg">
          <path d="M8 4v16l10-8-10-8z"/>
        </svg>
      </div>
      <div class="pause-icon">
        <svg viewBox="0 0 24 24" fill="currentColor" xmlns="http://www.w3.org/2000/svg">
          <path d="M6 4h4v16H6V4zm8 0h4v16h-4V4z"/>
        </svg>
      </div>
    </div>
  </button>
</template>

<script>
export default {
  name: 'PlayPauseButton',
  props: {
    isPlaying: {
      type: Boolean,
      default: false
    },
    size: {
      type: String,
      default: 'medium',
      validator: (value) => ['small', 'medium', 'large'].includes(value)
    }
  },
  emits: ['toggle', 'update:isPlaying'],
  methods: {
    handleClick() {
      const newState = !this.isPlaying;
      this.$emit('toggle', newState);
      this.$emit('update:isPlaying', newState);
    }
  }
}
</script>

<style scoped>
.play-pause-button {
  background: none;
  border: none;
  cursor: pointer;
  padding: 12px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: transform 0.2s ease;
  color: inherit;
  outline: none;
}

.play-pause-button:hover {
  transform: scale(1.1);
}

.play-pause-button:active {
  transform: scale(0.95);
}

.play-pause-button:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: 2px;
}

.icon-container {
  position: relative;
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.play-icon,
.pause-icon {
  position: absolute;
  width: 100%;
  height: 100%;
  transition: opacity 0.3s ease, transform 0.3s ease;
  display: flex;
  align-items: center;
  justify-content: center;
}

.play-icon {
  opacity: 1;
  transform: scale(1) rotate(0deg) translateX(1px);
}

.pause-icon {
  opacity: 0;
  transform: scale(0.8) rotate(90deg);
}

.play-pause-button.playing .play-icon {
  opacity: 0;
  transform: scale(0.8) rotate(-90deg) translateX(1px);
}

.play-pause-button.playing .pause-icon {
  opacity: 1;
  transform: scale(1) rotate(0deg);
}

.play-icon svg,
.pause-icon svg {
  width: 100%;
  height: 100%;
  fill: currentColor;
}

.play-pause-button.small .icon-container {
  width: 18px;
  height: 18px;
}

.play-pause-button.medium .icon-container {
  width: 24px;
  height: 24px;
}

.play-pause-button.large .icon-container {
  width: 32px;
  height: 32px;
}
</style>


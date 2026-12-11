import { SPEED_STEPS, SPEED_DEFAULT, nearestSpeedIndex } from './autoscroll.js';
import { setIcon } from './icons.js';

const TOOLBAR_MENU_GAP = 8;

export class ToolbarMenu {
  constructor(button, popup, autoScroll, onOpen = () => {}) {
    this.button = button;
    this.popup = popup;
    this.scrollToggle = popup.querySelector('#auto-scroll-toggle');
    setIcon(button, 'menu');
    button.addEventListener('click', () => {
      popup.classList.toggle('hidden');
      if (popup.classList.contains('hidden')) return;
      onOpen();
      this.place();
    });
    document.addEventListener('click', (e) => {
      if (!button.contains(e.target) && !popup.contains(e.target)) this.close();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') this.close();
    });
    this.bindAutoScroll(autoScroll);
  }

  place() {
    const box = this.button.getBoundingClientRect();
    const widest = window.innerWidth - this.popup.offsetWidth - TOOLBAR_MENU_GAP;
    const top = box.bottom + TOOLBAR_MENU_GAP / 2;
    this.popup.style.top = `${top}px`;
    this.popup.style.maxHeight = `${window.innerHeight - top - TOOLBAR_MENU_GAP}px`;
    this.popup.style.left = `${Math.max(TOOLBAR_MENU_GAP, Math.min(box.right - this.popup.offsetWidth, widest))}px`;
  }

  close() {
    this.popup.classList.add('hidden');
  }

  showRunning(running) {
    this.scrollToggle.classList.toggle('active', running);
    this.scrollToggle.textContent = running ? 'on' : 'off';
  }

  bindAutoScroll(autoScroll) {
    const speedSlider = this.popup.querySelector('#auto-scroll-speed');
    const speedValue = this.popup.querySelector('#auto-scroll-speed-value');
    speedSlider.max = String(SPEED_STEPS.length - 1);
    const showSpeed = () => {
      speedSlider.value = String(nearestSpeedIndex(autoScroll.speed));
      speedValue.value = String(autoScroll.speed);
    };
    showSpeed();
    this.scrollToggle.addEventListener('click', () => autoScroll.toggle());
    speedSlider.addEventListener('input', () => {
      autoScroll.setSpeed(SPEED_STEPS[Number(speedSlider.value)]);
      showSpeed();
    });
    speedValue.addEventListener('change', () => {
      autoScroll.setSpeed(Number(speedValue.value) || SPEED_DEFAULT);
      showSpeed();
    });
  }
}

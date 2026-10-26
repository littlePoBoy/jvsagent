// @vitest-environment jsdom

import { createApp, nextTick } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'

import AgentComposer from './AgentComposer.vue'

afterEach(() => {
  document.body.innerHTML = ''
})

describe('任务输入框', () => {
  it('根据内容自动调整高度', async () => {
    const root = document.createElement('div')
    document.body.append(root)
    const app = createApp(AgentComposer, {
      modelValue: '',
      inputId: 'scheduled-task-input',
      label: '安排任务',
      placeholder: '安排任务',
      submitLabel: '创建定时任务',
      deviceList: null,
      isLoadingDevices: false,
      deviceError: '',
    })
    app.mount(root)
    await nextTick()

    const textarea = root.querySelector<HTMLTextAreaElement>('textarea')
    expect(textarea).not.toBeNull()
    Object.defineProperty(textarea!, 'scrollHeight', {
      configurable: true,
      value: 96,
    })

    textarea!.value = '每天下午 14:30 汇总过去 24 小时的报警消息'
    textarea!.dispatchEvent(new Event('input'))
    await nextTick()

    expect(textarea!.style.height).toBe('96px')
    app.unmount()
  })
})

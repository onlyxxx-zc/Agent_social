/**
 * SSE reader for workflow streaming.
 * Buffers partial lines so multi-byte chunks never break JSON parsing.
 */
export async function handleSSEStream(response, callbacks) {
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`)
  }
  if (!response.body) {
    throw new Error('当前浏览器不支持流式响应')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let ended = false

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''

    for (const line of lines) {
      if (!line.startsWith('data: ')) continue
      try {
        const { type, data } = JSON.parse(line.slice(6))
        switch (type) {
          case 'init':
            callbacks.onInit?.(data)
            break
          case 'topic':
            callbacks.onTopic?.(data.title)
            break
          case 'start':
            callbacks.onStart?.(data)
            break
          case 'resume':
            callbacks.onResume?.(data)
            break
          case 'llm_start':
            callbacks.onLlmStart?.(data)
            break
          case 'llm_token':
            callbacks.onLlmToken?.(data.content)
            break
          case 'llm_end':
            callbacks.onLlmEnd?.(data)
            break
          case 'done':
            ended = true
            callbacks.onDone?.(data)
            break
          case 'error':
            ended = true
            callbacks.onError?.(data.message)
            break
          default:
            break
        }
      } catch (error) {
        console.error('解析 SSE 数据失败:', error, line)
      }
    }
  }
  return ended
}

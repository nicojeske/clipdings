import Api from './Api'

const service = {
  getConfig() {
    return Api().get('/api/config')
  },
  getAdminConfig() {
    return Api().get('/api/admin/config')
  },
  updateConfig(config) {
    return Api().put('/api/admin/config', {
      config,
    })
  },
  // A sample of the message about new Lore Suggestions, to this address. A refusal is {error}.
  testLoreWebhook(url) {
    return Api().post('/api/admin/group-lore/test-webhook', { webhook_url: url })
  },
  resetDatabase(options) {
    const payload = options ? { options } : undefined
    return Api().post('/api/admin/reset-database', payload)
  },
  startTranscoding() {
    return Api().post('/api/admin/transcoding/start')
  },
  startTranscodingVideo(id) {
    return Api().post(`/api/admin/transcoding/start/${id}`)
  },
  cancelTranscoding() {
    return Api().post('/api/admin/transcoding/cancel')
  },
}

export default service

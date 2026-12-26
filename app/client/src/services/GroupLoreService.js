import Api from './Api'

const service = {
  get() {
    return Api().get('/api/admin/group-lore')
  },
}

export default service

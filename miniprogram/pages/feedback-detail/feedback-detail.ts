// 预设反馈详情数据
const MOCK_DATA: Record<number, any> = {
  1: {
    id: 1,
    type: '功能异常',
    title: 'AI回答的热水时间与实际不符',
    desc: '我在AI助手中询问宿舍热水供应时间，AI回答的是11:30-14:00和17:00-23:30，但实际我们楼的热水供应时间已经调整了，希望核实更新。',
    status: '已解决',
    createTime: '2026-04-07 14:30',
    result: '已核实并更新热水时间数据源！南星区各楼栋热水供应时间已同步更新为最新数据。',
    messages: [
      { id: 1, sender: 'user', senderName: '我', content: '我在AI助手询问宿舍热水供应时间，回答是11:30-14:00和17:00-23:30，但实际我们南星区3号楼的热水时间已经调整为12:00-14:00和18:00-24:00了', time: '2026-04-07 14:30' },
      { id: 2, sender: 'admin', senderName: '客服小智', content: '收到您的反馈！📝 我们立即安排工作人员核实各楼栋的热水供应情况。预计24小时内给您答复~', time: '2026-04-07 15:20' },
      { id: 3, sender: 'admin', senderName: '管理员', content: '经核实，南星区部分楼栋确实进行了热水供应时间调整。✅ 我们已更新数据源，AI将根据楼栋给出更准确的回答。感谢您帮助我们发现这个问题！', time: '2026-04-08 10:15' }
    ]
  },
  2: {
    id: 2,
    type: '信息缺失',
    title: '创业补贴材料清单不全',
    desc: '关于大学生创业补贴的申请材料清单，AI回答的内容比星云大学公开服务页发布的少了2项材料：营业执照副本和经营场所证明。',
    status: '处理中',
    createTime: '2026-04-06 09:15',
    result: '',
    messages: [
      { id: 1, sender: 'user', senderName: '我', content: '关于创业补贴的问题，AI给出的材料清单比星云大学公开服务页少了营业执照副本和经营场所证明这两项，可能会导致同学准备不齐全', time: '2026-04-06 09:15' },
      { id: 2, sender: 'admin', senderName: '客服小智', content: '非常感谢您的细心反馈！🙏 我们正在与教务服务处核对最新的政策文件，确认后会及时更新知识库内容。预计3个工作日内完成核对。', time: '2026-04-06 11:30' }
    ]
  },
  3: {
    id: 3,
    type: '体验建议',
    title: '希望能增加语音播报速度调节',
    desc: 'AI助手的朗读功能很好用，但语速固定，对于不同用户来说可能偏快或偏慢，希望能增加语速调节选项。',
    status: '处理中',
    createTime: '2026-04-05 20:00',
    result: '',
    messages: [
      { id: 1, sender: 'user', senderName: '我', content: '建议增加语音播报速度调节功能，有时候语速对我来说有点快了，希望能有慢速、正常、快速三个选项可以选择', time: '2026-04-05 20:00' },
      { id: 2, sender: 'admin', senderName: '客服小智', content: '感谢您的宝贵建议！💡 语音播报速度调节功能已在开发计划中，我们会尽快安排上线。届时您可以在设置中选择合适的语速~ 敬请期待！', time: '2026-04-06 09:45' }
    ]
  }
}

Component({
  data: {
    feedbackId: 0,
    feedbackDetail: {
      id: 0, type: '', title: '', desc: '', status: '', createTime: '', result: ''
    },
    userAvatar: '/image/icon1.jpg',
    chatMessages: [] as Array<{id: number, sender: string, senderName: string, content: string, time: string}>,
  },

  lifetimes: {
    attached() {
      // 获取用户头像
      try {
        const app = getApp<IAppOption>()
        const avatar = app.globalData.userInfo?.avatar
          || app.globalData.wxUserInfo?.avatarUrl
        if (avatar) {
          this.setData({ userAvatar: avatar })
        }
      } catch (e) {}

      // 获取路由参数中的 id
      this.loadFromRoute()
    }
  },

  pageLifetimes: {
    show() {
      // 页面再次显示时也尝试加载（兜底）
      if (!this.data.feedbackDetail.id) {
        this.loadFromRoute()
      }
    }
  },

  methods: {
    // 从路由获取 id 并加载数据
    loadFromRoute() {
      let id: number | null = null

      // 方式1: 通过 getCurrentPages 获取
      try {
        const pages = getCurrentPages()
        const currentPage = pages[pages.length - 1] as any
        if (currentPage?.options?.id !== undefined) {
          id = parseInt(currentPage.options.id)
        }
      } catch (e) {}

      // 方式2: 通过 this.options / this.data 获取
      if (!id) {
        try {
          const self = this as any
          if (self.is && self.data.id) {
            id = parseInt(self.data.id + '')
          }
        } catch (e) {}
      }

      // 如果都没拿到，默认显示第一条
      if (!id) {
        id = 1
      }

      this.loadFeedbackDetail(id)
    },

    loadFeedbackDetail(id: number) {
      const detail = MOCK_DATA[id]
      if (!detail) return

      console.log('=== 加载反馈详情 ===', id)

      this.setData({
        feedbackId: detail.id,
        feedbackDetail: {
          id: detail.id,
          type: detail.type,
          title: detail.title,
          desc: detail.desc,
          status: detail.status,
          createTime: detail.createTime,
          result: detail.result
        },
        chatMessages: detail.messages || []
      })
    },

    onCloseFeedback() {
      wx.showModal({
        title: '提示',
        content: '确定要关闭此反馈吗？关闭后将不再接收更新通知',
        success: (res) => {
          if (res.confirm) {
            wx.showToast({ title: '已关闭', icon: 'success' })
            setTimeout(() => { wx.navigateBack() }, 800)
          }
        }
      })
    }
  }
})

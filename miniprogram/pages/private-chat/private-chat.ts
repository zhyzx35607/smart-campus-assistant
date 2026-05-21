// 模拟聊天数据
const MOCK_USERS: Record<string, {name: string, avatar: string, school: string, status: string}> = {
  'wang': {
    name: '王学长',
    avatar: 'https://modao.cc/agent-py/media/generated_images/2026-04-07/aa1981e3a6d94c17abfdbd9ea07794fc.jpg',
    school: '计算机学院 · 2024级研',
    status: 'online'
  },
  'zhang': {
    name: '张同学',
    avatar: 'https://modao.cc/agent-py/media/generated_images/2026-04-07/8b2d6af6c1f2497e96d0d5e3b0343600.jpg',
    school: '软件工程 · 2023级',
    status: 'offline'
  },
  'li': {
    name: '李同学',
    avatar: 'https://modao.cc/agent-py/media/generated_images/2026-04-07/aa1981e3a6d94c17abfdbd9ea07794fc.jpg',
    school: '数据科学 · 2023级',
    status: 'online'
  }
}

// 模拟对话历史
const MOCK_CHATS: Record<string, Array<{id: number, content: string, isMe: boolean, time: string}>> = {
  'wang': [
    { id: 1, content: '你好！看到你发的帖子了，关于选课的问题', isMe: false, time: '10:23' },
    { id: 2, content: '是的，请问那个方法真的有效吗？', isMe: true, time: '10:25' },
    { id: 3, content: '亲测有效！我就是用这个方法选上的', isMe: false, time: '10:26' },
    { id: 4, content: '太感谢了！🙏', isMe: true, time: '10:27' },
  ],
  'zhang': [
    { id: 1, content: '同学你好！', isMe: false, time: '昨天 18:30' },
    { id: 2, content: '你好~有什么事吗？', isMe: true, time: '昨天 19:00' },
  ],
  'li': [
    { id: 1, content: '请问你知道图书馆怎么预约座位吗？', isMe: true, time: '09:15' },
    { id: 2, content: '知道的，在公众号上操作就行', isMe: false, time: '09:20' },
  ]
}

Component({
  data: {
    chatUserId: '',
    chatUser: {} as any,
    myAvatar: 'https://modao.cc/agent-py/media/generated_images/2026-04-07/547714c6f57d4e1f8fcf0a8b1b06eeae.jpg',
    messages: [] as any[],
    inputText: '',
    scrollTop: 0,
    scrollToView: '',
    showVoice: false,
    isRecording: false,
    recordTime: 0,
    currentTime: '',
    recordTimerId: null as number | null,
    showActionMenu: false
  },

  lifetimes: {
    attached() {
      // 获取当前时间
      const now = new Date()
      const hours = String(now.getHours()).padStart(2, '0')
      const minutes = String(now.getMinutes()).padStart(2, '0')
      this.setData({ currentTime: `${hours}:${minutes}` })
    }
  },

  pageLifetimes: {
    show() {
      const pages = getCurrentPages()
      const currentPage = pages[pages.length - 1] as any
      const options = currentPage.options || {}
      
      const userId = options.userId || 'wang'
      const userName = decodeURIComponent(options.userName || '')
      
      let userInfo = MOCK_USERS[userId]
      if (!userInfo) {
        userInfo = {
          name: userName || '用户',
          avatar: 'https://modao.cc/agent-py/media/generated_images/2026-04-07/aa1981e3a6d94c17abfdbd9ea07794fc.jpg',
          school: '浙大城市学院',
          status: Math.random() > 0.5 ? 'online' : 'offline'
        }
      }

      const messages = MOCK_CHATS[userId] || []
      
      // 设置导航栏标题
      wx.setNavigationBarTitle({ title: userInfo.name })

      this.setData({
        chatUserId: userId,
        chatUser: {
          ...userInfo,
          online: userInfo.status === 'online'
        },
        messages
      })

      // 滚动到底部
      setTimeout(() => {
        this.scrollToBottom()
      }, 100)
    }
  },

  methods: {
    goBack() {
      wx.navigateBack()
    },

    goToProfile() {
      wx.navigateTo({
        url: `/pages/user-profile/user-profile?userId=${encodeURIComponent(this.data.chatUserId)}&name=${encodeURIComponent(this.data.chatUser.name)}`
      })
    },

    showMoreMenu() {
      this.setData({ showActionMenu: true })
    },

    hideActionMenu() {
      this.setData({ showActionMenu: false })
    },

    clearChatHistory() {
      this.hideActionMenu()
      wx.showModal({
        title: '提示',
        content: '确定要清空与「' + this.data.chatUser.name + '」的聊天记录吗？',
        success: (res) => {
          if (res.confirm) {
            this.setData({ messages: [] })
            wx.showToast({ title: '聊天记录已清空', icon: 'success' })
          }
        }
      })
    },

    deleteConversation() {
      this.hideActionMenu()
      wx.showModal({
        title: '提示',
        content: '确定要删除与「' + this.data.chatUser.name + '」的对话吗？',
        confirmColor: '#ef4444',
        success: (res) => {
          if (res.confirm) {
            wx.showToast({ title: '对话已删除', icon: 'success' })
            setTimeout(() => {
              wx.navigateBack()
            }, 800)
          }
        }
      })
    },

    scrollToBottom() {
      if (this.data.messages.length > 0) {
        const lastId = this.data.messages[this.data.messages.length - 1].id
        this.setData({
          scrollToView: `msg-${lastId}`,
          scrollTop: 999999
        })
      }
    },

    onInput(e: WechatMiniprogram.Input) {
      this.setData({ inputText: e.detail.value })
    },

    sendMsg() {
      const text = this.data.inputText.trim()
      if (!text) return

      const newMsg = {
        id: this.data.messages.length + 1,
        content: text,
        isMe: true,
        time: new Date().toTimeString().slice(0, 5)
      }

      this.setData({
        messages: [...this.data.messages, newMsg],
        inputText: ''
      })

      this.scrollToBottom()

      // 模拟对方回复
      setTimeout(() => {
        const replies = [
          '好的，我知道了！😊',
          '收到~谢谢你的分享！',
          '没问题，有需要随时联系我',
          '嗯嗯，明白了！',
          '好的好的 👌',
          '这个确实不错呢！',
          '我也觉得是这样~',
          '了解，回头细聊 💬'
        ]
        const reply = replies[Math.floor(Math.random() * replies.length)]
        
        const replyMsg = {
          id: this.data.messages.length + 1,
          content: reply,
          isMe: false,
          time: new Date().toTimeString().slice(0, 5)
        }

        this.setData({
          messages: [...this.data.messages, replyMsg]
        })
        this.scrollToBottom()
      }, 800 + Math.random() * 1500)
    },

    toggleVoice() {
      this.setData({ showVoice: !this.data.showVoice })
    },

    showEmoji() {
      wx.showToast({ title: '表情功能开发中', icon: 'none' })
    },

    startRecord() {
      this.setData({ isRecording: true, recordTime: 0 })
      
      let seconds = 0
      const that = this
      const recordTimer = setInterval(function() {
        seconds++
        that.setData({ recordTime: seconds })
        if (seconds >= 60) {
          clearInterval(recordTimer)
          that.stopRecord()
        }
      }, 1000)
      
      // 存储定时器ID到data中
      this.setData({ recordTimerId: recordTimer })
    },

    stopRecord() {
      if (!this.data.isRecording) return
      
      const timerId = this.data.recordTimerId
      if (timerId !== null) {
        clearInterval(timerId)
        this.setData({ recordTimerId: null })
      }
      
      const duration = this.data.recordTime
      
      this.setData({ isRecording: false, recordTime: 0 })
      
      if (duration >= 1) {
        wx.showToast({ title: `发送语音 ${duration}s`, icon: 'success' })
      } else {
        wx.showToast({ title: '录音时间太短', icon: 'none' })
      }
    },

    preventMove() {
      return
    }
  }
})

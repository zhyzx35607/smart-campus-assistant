Component({
  data: {
    keyword: '',
    conversations: [
      {
        userId: 'wang',
        name: '王学长',
        avatar: '/image/icon1.jpg',
        lastMsg: '太感谢了！🙏',
        lastTime: '10:27',
        unread: 0,
        online: true,
        pinned: false
      },
      {
        userId: 'zhang',
        name: '演示学员丙',
        avatar: '/image/icon1.jpg',
        lastMsg: '你好~有什么事吗？',
        lastTime: '昨天',
        unread: 2,
        online: false,
        pinned: false
      },
      {
        userId: 'li',
        name: '演示学员乙',
        avatar: '/image/icon1.jpg',
        lastMsg: '知道的，在公众号上操作就行',
        lastTime: '09:20',
        unread: 1,
        online: true,
        pinned: false
      },
      {
        userId: 'system',
        name: '系统通知',
        avatar: '/image/icon1.jpg',
        lastMsg: '您的帖子收到了新的评论',
        lastTime: '昨天',
        unread: 5,
        online: false,
        pinned: true
      }
    ],
    filteredList: [] as any[]
  },

  lifetimes: {
    attached() {
      this.setData({ filteredList: this.data.conversations })
    }
  },

  methods: {
    onSearch(e: WechatMiniprogram.Input) {
      const keyword = e.detail.value.toLowerCase()
      this.setData({ keyword })

      if (!keyword.trim()) {
        this.setData({ filteredList: this.data.conversations })
        return
      }

      const filtered = this.data.conversations.filter(item =>
        item.name.toLowerCase().includes(keyword)
      )
      this.setData({ filteredList: filtered })
    },

    goToChat(e: WechatMiniprogram.TouchEvent) {
      const userId = e.currentTarget.dataset.userid
      const userName = e.currentTarget.dataset.name

      if (userId === 'system') {
        wx.showToast({ title: '系统消息开发中', icon: 'none' })
        return
      }

      wx.navigateTo({
        url: `/pages/private-chat/private-chat?userId=${encodeURIComponent(userId)}&userName=${encodeURIComponent(userName)}`
      })
    },

    // 点击头像查看用户信息
    onAvatarTap(e: WechatMiniprogram.TouchEvent) {
      const userId = e.currentTarget.dataset.userid
      const userName = e.currentTarget.dataset.name

      if (userId === 'system') return

      wx.navigateTo({
        url: `/pages/user-profile/user-profile?userId=${encodeURIComponent(userId)}&name=${encodeURIComponent(userName)}`
      })
    },

    goCommunity() {
      wx.switchTab({ url: '/pages/community/community' })
    }
  }
})

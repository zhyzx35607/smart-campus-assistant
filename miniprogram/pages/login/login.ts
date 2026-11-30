Component({
  data: {
    isLoading: false,
    agreeProtocol: true,
    wxUserInfo: {
      nickName: '',
      avatarUrl: ''
    }
  },
  methods: {
    onAgreeChange(e: WechatMiniprogram.CustomEvent<{ value: string[] }>) {
      this.setData({ agreeProtocol: e.detail.value.length > 0 })
    },

    onWechatLogin() {
      wx.showToast({ title: '演示模式：无需微信登录', icon: 'none' })
    }
  }
})

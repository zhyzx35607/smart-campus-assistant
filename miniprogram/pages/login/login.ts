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
    onAgreeChange(e: WechatMiniprogram.CheckboxChange) {
      this.setData({ agreeProtocol: e.detail.value })
    },

    async onWechatLogin() {
      if (!this.data.agreeProtocol) {
        wx.showToast({ title: '请先同意用户协议', icon: 'none' })
        return
      }

      this.setData({ isLoading: true })

      try {
        // 获取用户信息
        const userProfile = await new Promise<WechatMiniprogram.GetUserProfileSuccessCallbackResult>((resolve, reject) => {
          wx.getUserProfile({
            desc: '用于完善用户资料',
            success: resolve,
            fail: reject
          })
        })

        // 保存微信用户信息到本地
        const wxUser = userProfile.userInfo
        this.setData({
          wxUserInfo: {
            nickName: wxUser.nickName,
            avatarUrl: wxUser.avatarUrl
          }
        })

        // 存储到全局和本地
        const app = getApp<IAppOption>()
        app.globalData.wxUserInfo = wxUser
        
        try {
          wx.setStorageSync('wxUserInfo', wxUser)
        } catch (e) {
          console.error('存储失败:', e)
        }

        wx.showToast({ title: '授权成功', icon: 'success' })

        // 延迟跳转到完善信息页面
        setTimeout(() => {
          wx.redirectTo({ url: '/pages/complete-profile/complete-profile' })
        }, 800)
        
      } catch (error: any) {
        console.error('登录失败:', error)
        if (error.errMsg && error.errMsg.includes('cancel')) {
          wx.showToast({ title: '已取消授权', icon: 'none' })
        } else {
          wx.showToast({ title: '登录失败，请重试', icon: 'none' })
        }
      } finally {
        this.setData({ isLoading: false })
      }
    }
  }
})

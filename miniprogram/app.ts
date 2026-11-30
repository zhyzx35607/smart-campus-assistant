App<IAppOption>({
  onLaunch() {
    wx.login({
      success: res => { console.log(res.code) }
    })

    // 从本地存储恢复用户兴趣标签
    try {
      const savedTags = wx.getStorageSync('userInterestTags')
      if (savedTags && Array.isArray(savedTags)) {
        this.globalData.userTags = savedTags
      }
    } catch (e) {
      console.error('读取标签失败:', e)
    }
  },
  globalData: {
    userInfo: {
      name: '演示学员甲',
      userRole: 'student',
      studentId: 'demo-001',
      college: '星算学院',
      grade: '2023级',
      avatar: '/image/icon1.jpg'
    },
    isLoggedIn: true,
    // 用户兴趣标签（基于问答历史自动生成）
    userTags: [] as Array<{ name: string, count: number, lastAsked: string }>
  }
})

// 模拟用户数据
const MOCK_USER_DB: Record<string, {
  name: string
  avatar: string
  school: string
  grade: string
  major: string
  bio: string
  tags: string[]
  posts: number
  followers: number
  following: number
}> = {
  'wang': {
    name: '王学长',
    avatar: 'https://modao.cc/agent-py/media/generated_images/2026-04-07/aa1981e3a6d94c17abfdbd9ea07794fc.jpg',
    school: '浙大城市学院',
    grade: '2024级研究生',
    major: '计算机科学与技术',
    bio: '2026届学生代表 | 热爱技术分享，喜欢帮助学弟学妹解决各种问题~ 🎓',
    tags: ['选课达人', '技术分享', '学生代表'],
    posts: 28,
    followers: 356,
    following: 128
  },
  'zhang': {
    name: '张同学',
    avatar: 'https://modao.cc/agent-py/media/generated_images/2026-04-07/8b2d6af6c1f2497e96d0d5e3b0343600.jpg',
    school: '浙大城市学院',
    grade: '2023级本科',
    major: '软件工程',
    bio: '软件工程大三在读 | 喜欢写代码和打篮球 🏀',
    tags: ['软件工程', '篮球', '代码'],
    posts: 15,
    followers: 192,
    following: 86
  },
  'li': {
    name: '李同学',
    avatar: 'https://modao.cc/agent-py/media/generated_images/2026-04-07/aa1981e3a6d94c17abfdbd9ea07794fc.jpg',
    school: '浙大城市学院',
    grade: '2023级本科',
    major: '数据科学',
    bio: '数据科学专业 | 对AI和数据分析很感兴趣 📊',
    tags: ['数据科学', 'AI', '图书馆'],
    posts: 9,
    followers: 145,
    following: 63
  }
}

Component({
  data: {
    userId: '',
    userInfo: {} as any,
    isFollowing: false,
    showActionSheet: false,
    myPosts: [
      { id: 1, title: '关于 2026 年选课系统崩溃后的补救措施（亲测有效）', date: '2026-04-07', likes: 520, comments: 128 },
      { id: 2, title: '分享一个很好用的校园网提速方法', date: '2026-04-05', likes: 234, comments: 56 },
      { id: 3, title: '图书馆预约座位的完整攻略', date: '2026-04-03', likes: 189, comments: 34 }
    ]
  },

  lifetimes: {
    attached() {
      const pages = getCurrentPages()
      const currentPage = pages[pages.length - 1] as any
      const options = currentPage.options || {}

      const userId = options.userId || options.name || 'wang'
      let userInfo = MOCK_USER_DB[userId]

      if (!userInfo) {
        // 默认数据
        userInfo = {
          name: decodeURIComponent(options.name || options.userName || '用户'),
          avatar: decodeURIComponent(options.avatar || '') || 'https://modao.cc/agent-py/media/generated_images/2026-04-07/aa1981e3a6d94c17abfdbd9ea07794fc.jpg',
          school: '浙大城市学院',
          grade: '在读',
          major: '',
          bio: '这个人很懒，什么都没写~',
          tags: [],
          posts: 0,
          followers: 0,
          following: 0
        }
      }

      wx.setNavigationBarTitle({ title: userInfo.name })

      this.setData({ userId, userInfo })
    }
  },

  methods: {
    goBack() {
      wx.navigateBack()
    },

    toggleFollow() {
      this.setData({ isFollowing: !this.data.isFollowing })
      wx.showToast({
        title: this.data.isFollowing ? '已关注' : '已取消关注',
        icon: 'none'
      })
    },

    onAvatarTap() {
      // 点击头像预览大图
      wx.previewImage({
        urls: [this.data.userInfo.avatar],
        current: this.data.userInfo.avatar
      })
    },

    showActions() {
      this.setData({ showActionSheet: true })
    },

    hideActions() {
      this.setData({ showActionSheet: false })
    },

    startChat() {
      this.hideActions()
      const user = this.data.userInfo
      wx.navigateTo({
        url: `/pages/private-chat/private-chat?userId=${encodeURIComponent(this.data.userId)}&userName=${encodeURIComponent(user.name)}`
      })
    },

    goToPostDetail(e: WechatMiniprogram.TouchEvent) {
      wx.navigateTo({ url: '/pages/post-detail/post-detail' })
    },

    preventMove() {
      return
    }
  }
})

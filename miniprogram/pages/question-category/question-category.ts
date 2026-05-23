Component({
  data: {
    categories: [
      {
        id: 1,
        name: '教务教学',
        icon: '📚',
        description: '选课、考试、成绩等教学相关问题',
        count: 28,
        percentage: 45,
        color: '#2563eb'
      },
      {
        id: 2,
        name: '后勤服务',
        icon: '🏠',
        description: '宿舍、报修、食堂等生活服务问题',
        count: 15,
        percentage: 24,
        color: '#10b981'
      },
      {
        id: 3,
        name: '财务报销',
        icon: '💰',
        description: '学费、缴费、补贴等财务咨询',
        count: 10,
        percentage: 16,
        color: '#f59e0b'
      },
      {
        id: 4,
        name: '就业指导',
        icon: '💼',
        description: '招聘、实习、创业等职业发展问题',
        count: 5,
        percentage: 8,
        color: '#8b5cf6'
      },
      {
        id: 5,
        name: '图书学术',
        icon: '📖',
        description: '图书馆、借阅、学术资源等问题',
        count: 4,
        percentage: 7,
        color: '#ef4444'
      }
    ],
    recentQuestions: [
      {
        id: 1,
        question: '如何申请大学生创业补贴？',
        categoryName: '财务报销',
        categoryColor: '#f59e0b',
        time: '今天 14:30',
        status: '已解决'
      },
      {
        id: 2,
        question: '宿舍空调不制冷怎么报修？',
        categoryName: '后勤服务',
        categoryColor: '#10b981',
        time: '昨天 09:15',
        status: '处理中'
      },
      {
        id: 3,
        question: '选课系统什么时候开放补退选？',
        categoryName: '教务教学',
        categoryColor: '#2563eb',
        time: '04-05 20:00',
        status: '已解决'
      }
    ]
  },

  methods: {
    // 可以点击进入某类问题的详细列表
    onCategoryTap(e: WechatMiniprogram.TouchEvent) {
      const id = e.currentTarget.dataset.id
      console.log('点击分类:', id)
      // 预留跳转
    }
  }
})

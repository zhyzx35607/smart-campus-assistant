Component({
  data: {
    feedbackList: [
      { id: 1, type: '功能异常', title: 'AI回答的热水时间与实际不符', desc: '我在AI助手中询问宿舍热水供应时间，AI回答的是11:30-14:00和17:00-23:30，但实际我们楼的热水供应时间已经调整了，希望核实更新。', status: '已解决', createTime: '2026-04-07 14:30', replyCount: 3 },
      { id: 2, type: '信息缺失', title: '创业补贴材料清单不全', desc: '关于大学生创业补贴的申请材料清单，AI回答的内容比学校官网发布的少了2项材料：营业执照副本和经营场所证明。', status: '处理中', createTime: '2026-04-06 09:15', replyCount: 2 },
      { id: 3, type: '体验建议', title: '希望能增加语音播报速度调节', desc: 'AI助手的朗读功能很好用，但语速固定，对于不同用户来说可能偏快或偏慢，希望能增加语速调节选项。', status: '处理中', createTime: '2026-04-05 20:00', replyCount: 2 }
    ],
    pendingCount: 2,
    resolvedCount: 1
  },

  methods: {
    goToNewFeedback() {
      wx.navigateTo({ url: '/pages/new-feedback/new-feedback' })
    },

    goToDetail(e: WechatMiniprogram.TouchEvent) {
      const id = e.currentTarget.dataset.id
      wx.navigateTo({ url: `/pages/feedback-detail/feedback-detail?id=${id}` })
    }
  }
})

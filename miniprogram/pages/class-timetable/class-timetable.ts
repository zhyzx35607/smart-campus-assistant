Page({
  data: {
    timetableUrl: 'https://zhyzx35607.github.io/smart-campus-assistant/?route=class-timetable'
  },

  onLoad(options: { route?: string; api_base?: string; student_id?: string }) {
    const route = options.route === 'exam-itinerary'
      ? 'exam-itinerary'
      : options.route === 'grade-planner' ? 'grade-planner' : 'class-timetable'
    const launchOptions = [
      options.api_base ? `api_base=${encodeURIComponent(options.api_base)}` : '',
      options.student_id ? `student_id=${encodeURIComponent(options.student_id)}` : '',
    ].filter(Boolean).join('&')
    this.setData({
      timetableUrl: `https://zhyzx35607.github.io/smart-campus-assistant/?route=${route}${launchOptions ? `#${launchOptions}` : ''}`
    })
    wx.setNavigationBarTitle({
      title: route === 'exam-itinerary' ? '考试安排' : route === 'grade-planner' ? '课程成绩目标' : '课表与手机日历'
    })
  }
})

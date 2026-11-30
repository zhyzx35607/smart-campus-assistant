/// <reference path="./types/index.d.ts" />

interface IAppOption {
  globalData: {
    wxUserInfo?: WechatMiniprogram.UserInfo
    userInfo?: {
      name: string
      userRole: 'student' | 'teacher'
      studentId?: string
      teacherId?: string
      college: string
      grade?: string
      avatar: string
      phone?: string
    }
    isLoggedIn: boolean
    userTags?: Array<{
      name: string
      count: number
      lastAsked: string
    }>
  }
  userInfoReadyCallback?: WechatMiniprogram.GetUserInfoSuccessCallback,
}

server: {
  host: '0.0.0.0', // Cho phép truy cập từ LAN
  proxy: {
    '/api': {
      target: 'http://192.168.0.101:8000', // Sử dụng IP LAN thực tế để proxy ổn định hơn
      changeOrigin: true,
      secure: false,
    },
    '/ws': {
      target: 'ws://192.168.0.101:8000', // Sửa lỗi ECONNABORTED bằng cách trỏ thẳng IP LAN
      ws: true,
      changeOrigin: true,
      secure: false,
    },
  },
},
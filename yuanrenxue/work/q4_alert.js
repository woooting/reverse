successAlert = function (message, time) {
    let option = {
        hook: {
            initStart: function () {
            }
        },
        popupTime: time || 2,
        title: '通知！',
        displayProgressBar: true,
        displayProgressBarPos: 'top',
        displayProgressBarColor: 'green',
        // dragOverflow: true,
        content: '<i class="fas fa-check" style="color: deepskyblue"></i>' + message,
    };
    ModalLayer.alert(option)
};

failedAlert = function (message, time) {
    let option = {
        popupTime: time || 2,
        hook: {
            initStart: function () {
            }
        },
        displayProgressBar: true,
        displayProgressBarPos: 'top',
        displayProgressBarColor: 'red',
        content: '<i class="fas fa-times" style="color: red"></i>' + message,
    };
    ModalLayer.msg(option)
};


